import json
import logging
from decimal import Decimal, InvalidOperation

from django.conf import settings
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import AuthenticationForm
from django.db import transaction
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from .forms import RegistrationForm
from .models import Category, Order, OrderItem, Product
from .payments import PaymentGatewayError, create_payment, fetch_payment

logger = logging.getLogger(__name__)

MILK_PRICES = {'Обычное молоко': Decimal('0'), 'Безлактозное': Decimal('50'), 'Овсяное': Decimal('70')}
SYRUP_PRICES = {'Без сиропа': Decimal('0'), 'Ванильный': Decimal('40'), 'Карамельный': Decimal('40')}


def catalog(request):
    categories = Category.objects.all()
    selected_category = request.GET.get('category')

    products = Product.objects.select_related('category')
    if selected_category:
        products = products.filter(category__slug=selected_category)

    return render(request, 'catalog.html', {
        'categories': categories,
        'products': products,
        'selected_category': selected_category,
        'base_path': '',
        'auth_enabled': True,
        'checkout_url': reverse('checkout'),
        'login_url': reverse('login'),
    })


def _safe_next_url(request):
    candidate = request.POST.get('next') or request.GET.get('next')
    if candidate and url_has_allowed_host_and_scheme(
        candidate, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    ):
        return candidate
    return reverse('catalog')


def register(request):
    if request.user.is_authenticated:
        return redirect('account')

    form = RegistrationForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        user = form.save()
        login(request, user)
        return redirect(_safe_next_url(request))
    return render(request, 'auth_form.html', {
        'form': form,
        'title': 'Создать аккаунт',
        'submit_label': 'Зарегистрироваться',
        'alternate_url': reverse('login'),
        'alternate_label': 'Уже есть аккаунт? Войти',
    })


def sign_in(request):
    if request.user.is_authenticated:
        return redirect('account')

    form = AuthenticationForm(request, data=request.POST if request.method == 'POST' else None)
    form.fields['username'].label = 'Имя пользователя'
    form.fields['password'].label = 'Пароль'
    if request.method == 'POST' and form.is_valid():
        login(request, form.get_user())
        return redirect(_safe_next_url(request))
    return render(request, 'auth_form.html', {
        'form': form,
        'title': 'Войти',
        'submit_label': 'Войти',
        'alternate_url': reverse('register'),
        'alternate_label': 'Нет аккаунта? Зарегистрироваться',
        'login_form': True,
    })


@require_POST
def sign_out(request):
    logout(request)
    return redirect('catalog')


@login_required
def account(request):
    orders = request.user.orders.prefetch_related('items')
    return render(request, 'account.html', {'orders': orders})


def _price_item(product, options):
    if not isinstance(options, dict):
        raise ValueError('Некорректные параметры товара.')

    if product.category.slug != 'coffee':
        if options:
            raise ValueError('У этого товара нельзя изменить состав.')
        return product.price, ''

    size = options.get('size', '200')
    milk = options.get('milk', 'Обычное молоко')
    syrup = options.get('syrup', 'Без сиропа')
    extra_shot = options.get('extraShot', False)
    if (not isinstance(size, str) or size not in ('200', '300')
            or not isinstance(milk, str) or milk not in MILK_PRICES
            or not isinstance(syrup, str) or syrup not in SYRUP_PRICES):
        raise ValueError('Выбраны неизвестные параметры напитка.')
    if not isinstance(extra_shot, bool):
        raise ValueError('Некорректный параметр дополнительного шота.')

    is_espresso = 'эспрессо' in product.name.casefold()
    extra = Decimal('50') if size == '300' else Decimal('0')
    labels = [f'{size} мл']
    if not is_espresso:
        extra += MILK_PRICES[milk] + SYRUP_PRICES[syrup]
        labels.append(milk)
        if syrup != 'Без сиропа':
            labels.append(f'Сироп: {syrup.lower()}')
    if extra_shot:
        extra += Decimal('60')
        labels.append('Дополнительный шот')
    return product.price + extra, ' · '.join(labels)


def _payment_matches_order(payment, order):
    if not isinstance(payment, dict):
        return False
    metadata = payment.get('metadata') or {}
    amount = payment.get('amount') or {}
    if not isinstance(metadata, dict) or not isinstance(amount, dict):
        return False
    try:
        payment_total = Decimal(amount.get('value', '')).quantize(Decimal('0.01'))
    except (InvalidOperation, TypeError, ValueError):
        return False
    return (
        str(metadata.get('order_id')) == str(order.pk)
        and amount.get('currency') == 'RUB'
        and payment_total == order.total
        and payment.get('id') == order.payment_id
    )


def _apply_payment_status(order, payment):
    if not _payment_matches_order(payment, order):
        raise PaymentGatewayError('YooKassa payment does not match the order')
    if payment.get('status') == 'succeeded' and payment.get('paid') is True:
        order.status = Order.Status.PAID
    elif payment.get('status') == 'canceled':
        order.status = Order.Status.CANCELED
    order.save(update_fields=['status'])


@require_POST
def checkout(request):
    if not request.user.is_authenticated:
        return JsonResponse({'error': 'Войдите в аккаунт, чтобы оформить заказ.'}, status=401)

    if not settings.YOOKASSA_SHOP_ID or not settings.YOOKASSA_SECRET_KEY:
        return JsonResponse({
            'error': 'Онлайн-оплата ещё не настроена. Пожалуйста, свяжитесь с кофейней.',
            'code': 'payment_not_configured',
        }, status=503)

    try:
        payload = json.loads(request.body)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return JsonResponse({'error': 'Не удалось прочитать корзину.'}, status=400)
    if not isinstance(payload, dict) or not isinstance(payload.get('items'), list):
        return JsonResponse({'error': 'Корзина пуста или имеет неверный формат.'}, status=400)
    if not payload['items'] or len(payload['items']) > 50:
        return JsonResponse({'error': 'В корзине должно быть от 1 до 50 позиций.'}, status=400)

    try:
        with transaction.atomic():
            order_items = []
            total = Decimal('0.00')
            for entry in payload['items']:
                if not isinstance(entry, dict):
                    raise ValueError('Некорректная позиция корзины.')
                product_id = entry.get('product_id')
                quantity = entry.get('quantity')
                if (not isinstance(product_id, int) or isinstance(product_id, bool)
                        or not 1 <= product_id <= 2**63 - 1
                        or not isinstance(quantity, int) or isinstance(quantity, bool)
                        or not 1 <= quantity <= 20):
                    raise ValueError('Некорректное количество товара.')
                product = Product.objects.select_related('category').get(pk=product_id)
                price, customization = _price_item(product, entry.get('options', {}))
                total += price * quantity
                order_items.append((product, price, customization, quantity))

            order = Order.objects.create(user=request.user, total=total)
            OrderItem.objects.bulk_create([
                OrderItem(
                    order=order,
                    product=product,
                    product_name=product.name,
                    customization=customization,
                    price=price,
                    quantity=quantity,
                )
                for product, price, customization, quantity in order_items
            ])
    except Product.DoesNotExist:
        return JsonResponse({'error': 'Один из товаров больше недоступен.'}, status=400)
    except ValueError as error:
        return JsonResponse({'error': str(error)}, status=400)

    return_url = request.build_absolute_uri(reverse('payment_return', args=[order.pk]))
    try:
        payment = create_payment(order, return_url)
    except PaymentGatewayError:
        logger.exception('Could not create YooKassa payment for order %s', order.pk)
        order.status = Order.Status.PAYMENT_FAILED
        order.save(update_fields=['status'])
        return JsonResponse({
            'error': 'Не удалось создать платёж. Попробуйте ещё раз позже.',
            'code': 'payment_unavailable',
        }, status=502)

    order.payment_id = payment['id']
    order.save(update_fields=['payment_id'])
    return JsonResponse({'redirect_url': payment['confirmation']['confirmation_url']})


@login_required
def payment_return(request, order_id):
    order = get_object_or_404(
        Order.objects.prefetch_related('items'),
        pk=order_id,
        user=request.user,
    )
    payment_error = False
    if order.payment_id and order.status == Order.Status.PENDING:
        try:
            _apply_payment_status(order, fetch_payment(order.payment_id))
        except PaymentGatewayError:
            logger.exception('Could not verify YooKassa payment for order %s', order.pk)
            payment_error = True
    return render(request, 'payment_return.html', {'order': order, 'payment_error': payment_error})


@csrf_exempt
@require_POST
def yookassa_webhook(request):
    try:
        event = json.loads(request.body)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return JsonResponse({'error': 'Invalid JSON'}, status=400)
    if not isinstance(event, dict) or event.get('event') not in ('payment.succeeded', 'payment.canceled'):
        return JsonResponse({'status': 'ignored'})
    payment_object = event.get('object')
    if not isinstance(payment_object, dict):
        return JsonResponse({'error': 'Missing payment ID'}, status=400)
    payment_id = payment_object.get('id')
    if not payment_id:
        return JsonResponse({'error': 'Missing payment ID'}, status=400)
    order = Order.objects.filter(payment_id=payment_id).first()
    if order is None:
        return JsonResponse({'error': 'Order not found'}, status=503)
    try:
        payment = fetch_payment(payment_id)
        _apply_payment_status(order, payment)
    except PaymentGatewayError:
        logger.exception('Could not verify YooKassa webhook for order %s', order.pk)
        return JsonResponse({'error': 'Payment verification failed'}, status=502)
    return JsonResponse({'status': 'ok'})
