import base64
import json
import uuid
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from django.conf import settings


class PaymentGatewayError(Exception):
    pass


def _request(method, path, payload=None, idempotency_key=None):
    credentials = f'{settings.YOOKASSA_SHOP_ID}:{settings.YOOKASSA_SECRET_KEY}'.encode()
    headers = {
        'Authorization': f'Basic {base64.b64encode(credentials).decode()}',
        'Content-Type': 'application/json',
    }
    if idempotency_key:
        headers['Idempotence-Key'] = idempotency_key
    body = json.dumps(payload).encode() if payload is not None else None
    request = Request(
        f'https://api.yookassa.ru/v3/{path}',
        data=body,
        headers=headers,
        method=method,
    )
    try:
        with urlopen(request, timeout=15) as response:
            result = json.loads(response.read())
    except (HTTPError, URLError, TimeoutError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise PaymentGatewayError('YooKassa API request failed') from error
    if not isinstance(result, dict):
        raise PaymentGatewayError('Unexpected response from YooKassa')
    return result


def create_payment(order, return_url):
    result = _request(
        'POST',
        'payments',
        {
            'amount': {'value': f'{order.total:.2f}', 'currency': 'RUB'},
            'capture': True,
            'confirmation': {'type': 'redirect', 'return_url': return_url},
            'description': f'Заказ №{order.pk} — Кофе с тобой',
            'metadata': {'order_id': str(order.pk)},
        },
        idempotency_key=str(uuid.uuid4()),
    )
    confirmation = result.get('confirmation') or {}
    if not result.get('id') or not confirmation.get('confirmation_url'):
        raise PaymentGatewayError('YooKassa did not return a confirmation URL')
    return result


def fetch_payment(payment_id):
    return _request('GET', f'payments/{payment_id}')
