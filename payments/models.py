from django.db import models
from django.conf import settings

class Payment(models.Model):
    STATUS_CHOICES = [
        ("CREATED", "Created"),
        ("PAID", "Paid"),
        ("FAILED", "Failed"),
        ("PENDING", "Pending"),
    ]
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='payments')
    ad = models.ForeignKey("ads.Ad", on_delete=models.SET_NULL, null=True, related_name="payments")
    order_id = models.CharField(max_length=64, unique=True)
    cf_order_id = models.CharField(max_length=64, blank=True, null=True)
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    currency = models.CharField(max_length=10, default='INR')
    status = models.CharField(max_length=16, choices=STATUS_CHOICES, default="CREATED")
    payment_method = models.CharField(max_length=50, blank=True, null=True)  # upi, card, netbanking
    payment_session_id = models.TextField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.user.email} | {self.order_id} | {self.status}"
