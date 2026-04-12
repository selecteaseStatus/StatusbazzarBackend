from django.urls import path
from . import views

urlpatterns = [
    path('' , views.create_order, name='create-order' ),
    path('verify/' , views.verify_order, name='verify-order' ),
    path('success/' , views.payment_success, name='payment-success' ),
    path('history/', views.transaction_history),
    path("refund/<int:ad_id>/", views.initiate_refund, name="initiate_refund"),
    path("refund/<int:ad_id>/check/", views.check_refund_status, name="check_refund_status"),
]