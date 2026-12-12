from django.shortcuts import render

from .models import Category, Product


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
    })
