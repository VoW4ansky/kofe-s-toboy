from django.urls import path

from . import views

urlpatterns = [
    path('', views.catalog, name='catalog'),
    path('accounts/register/', views.register, name='register'),
    path('accounts/login/', views.sign_in, name='login'),
    path('accounts/logout/', views.sign_out, name='logout'),
    path('account/', views.account, name='account'),
    path('checkout/', views.checkout, name='checkout'),
    path('payments/return/<int:order_id>/', views.payment_return, name='payment_return'),
    path('payments/yookassa/webhook/', views.yookassa_webhook, name='yookassa_webhook'),
]
