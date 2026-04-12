# serializers.py
from rest_framework import serializers
from .models import Ad

class AdCreateSerializer(serializers.ModelSerializer):
    industries = serializers.ListField(
        child=serializers.ChoiceField(choices=Ad.INDUSTRY_CHOICES),
        allow_empty=False
    )
    target_customers = serializers.ListField(
        child=serializers.ChoiceField(choices=Ad.TARGET_CUSTOMER_CHOICES),
        allow_empty=False
    )
    # price is computed in view; don't accept from client
    price = serializers.IntegerField(read_only=True)

    class Meta:
        model = Ad
        fields = [
            "ad_type",
            "industries", "target_customers",
            "duration",
            "platform",
            "price",     
            "expected_reach",
            "need_editing",
            "product_url", 
            "file",
            "payment_completed",
            "verify_before_submit",
        ]

class AdSerializer(serializers.ModelSerializer):
    ad_type_display     = serializers.CharField(source="get_ad_type_display", read_only=True)
    duration_display    = serializers.CharField(source="get_duration_display", read_only=True)
    status_display      = serializers.CharField(source="get_status_display", read_only=True)
    platform_display    = serializers.CharField(source="get_platform_display", read_only=True) 
    industries_display  = serializers.SerializerMethodField()
    targets_display     = serializers.SerializerMethodField()
    file_url            = serializers.SerializerMethodField()
    
    class Meta:
        model  = Ad
        fields = [
            "id",
            "ad_type", "ad_type_display",
            "industries", "industries_display",
            "target_customers", "targets_display",
            "duration", "duration_display",
            "price", "expected_reach",
            "payment_completed",
            "platform", "platform_display",
            "status", "status_display",      # 👈 NEW
            "need_editing", "verify_before_submit",
            "file", "file_url",
            "product_url",
            "client",
            "created_at", "updated_at",      # 👈 NEW
            "activated_at",                  # 👈 NEW
        ]
        read_only_fields = ["id", "price", "client", "file_url", "status", "created_at", "updated_at", "activated_at"]


    def get_industries_display(self, obj):
        lookup = dict(Ad.INDUSTRY_CHOICES)
        return [lookup.get(x, x) for x in (obj.industries or [])]

    def get_targets_display(self, obj):
        lookup = dict(Ad.TARGET_CUSTOMER_CHOICES)
        return [lookup.get(x, x) for x in (obj.target_customers or [])]

    def get_file_url(self, obj):
        if not obj.file:
            return None
        # storage usually returns absolute; build absolute as a fallback
        request = self.context.get("request")
        url = obj.file.url
        return request.build_absolute_uri(url) if request and not url.startswith("http") else url