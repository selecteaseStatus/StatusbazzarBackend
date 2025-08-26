from rest_framework import serializers
from .models import Client

class ClientSerializer(serializers.ModelSerializer):
    business_size_display = serializers.CharField(
        source='get_business_size_display', read_only=True
    )

    class Meta:
        model = Client
        fields = ['business', 'business_size', 'business_size_display', 'phone_number', 'whatsapp']
