from rest_framework import serializers
from .models import Ad

class AdCreateSerializer(serializers.ModelSerializer):
    # validate multi-selects against your choices
    industries = serializers.ListField(
        child=serializers.ChoiceField(choices=Ad.INDUSTRY_CHOICES),
        allow_empty=False,
    )
    target_customers = serializers.ListField(
        child=serializers.ChoiceField(choices=Ad.TARGET_CUSTOMER_CHOICES),
        allow_empty=False,
    )

    class Meta:
        model = Ad
        # client is set in .create() from context — not accepted from request
        fields = [
            "ad_type",
            "industries", "target_customers",
            "duration", "price", "expected_reach",
            "need_editing", "file", "verify_before_submit",
        ]

    def validate(self, attrs):
        if attrs.get("price", 0) < 0:
            raise serializers.ValidationError({"price": "Must be ≥ 0"})
        er = attrs.get("expected_reach")
        if er is not None and er < 0:
            raise serializers.ValidationError({"expected_reach": "Must be ≥ 0"})
        return attrs

    def create(self, validated_data):
        client = self.context["client"]  # provided by view
        return Ad.objects.create(client=client, **validated_data)
