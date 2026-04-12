from rest_framework import serializers
from .models import Client, ClientProfile


class ClientReadSerializer(serializers.ModelSerializer):
    business_size_display = serializers.CharField(source='get_business_size_display', read_only=True)

    class Meta:
        model  = Client
        fields = ["id", "business", "business_size", "business_size_display", "phone_number", "whatsapp"]


class ClientProfileReadSerializer(serializers.ModelSerializer):
    location_scope_display = serializers.CharField(source='get_location_scope_display', read_only=True)
    city_display           = serializers.CharField(source='get_city_display', read_only=True)

    class Meta:
        model  = ClientProfile
        fields = ["location_scope", "location_scope_display", "city", "city_display"]


class ClientProfileWriteSerializer(serializers.ModelSerializer):
    class Meta:
        model  = ClientProfile
        fields = ["location_scope", "city"]

    def validate(self, attrs):
        # enforce “city required if specific_city”
        scope = attrs.get("location_scope") or getattr(self.instance, "location_scope", None)
        city  = attrs.get("city") if "city" in attrs else getattr(self.instance, "city", None)
        if scope == "specific_city" and not city:
            raise serializers.ValidationError({"city": "Please select a city if scope is 'Specific City'."})
        return attrs
