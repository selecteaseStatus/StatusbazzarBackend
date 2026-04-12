# views_ad.py
import json
from rest_framework.decorators import api_view, permission_classes, parser_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.parsers import MultiPartParser, FormParser, JSONParser
from rest_framework.response import Response
from rest_framework import status
from django.shortcuts import get_object_or_404
from .models import Client, Ad
from .serializers import AdCreateSerializer, AdSerializer

PRICE_TABLE = {
    'whatsapp':  {24: 999,   48: 1799},
    'instagram': {24: 1499,  48: 2699},
    'combo':     {24: 1999,  48: 3499},
}


def _coerce_list(value):
    if value is None:
        return []
    if isinstance(value, list):
        return value
    if isinstance(value, str):
        s = value.strip()
        try:
            parsed = json.loads(s)
            if isinstance(parsed, list):
                return parsed
        except Exception:
            pass
        return [x.strip() for x in s.split(",") if x.strip()]
    return value


@api_view(["GET", "POST", "DELETE"])
@permission_classes([IsAuthenticated])
@parser_classes([MultiPartParser, FormParser, JSONParser])
def create_ad(request):
    user = request.user
    if not getattr(user, "is_client", False):
        return Response({"error": "Only client accounts can create ads."}, status=403)

    try:
        client = Client.objects.get(user=user)
    except Client.DoesNotExist:
        return Response({"error": "Client profile not found."}, status=403)

    # ── GET ───────────────────────────────────────────────────────────────────
    if request.method == "GET":
        qs = Ad.objects.filter(client=client).order_by("-created_at")

        # Filter by ad lifecycle status
        status_filter = request.query_params.get("status")
        VALID_STATUSES = {
            'draft', 'in_review', 'active',
            'qc_review', 'report_review', 'completed', 'rejected'
        }
        if status_filter and status_filter in VALID_STATUSES:
            qs = qs.filter(status=status_filter)

        # ✅ CHANGE 2 — Filter by moderation status (useful for admin views)
        moderation_filter = request.query_params.get("moderation_status")
        VALID_MOD_STATUSES = {'pending', 'passed', 'needs_human_review', 'auto_rejected'}
        if moderation_filter and moderation_filter in VALID_MOD_STATUSES:
            qs = qs.filter(moderation_status=moderation_filter)

        # Pagination
        page     = int(request.query_params.get("page", 1))
        per_page = int(request.query_params.get("per_page", 10))
        total    = qs.count()
        start    = (page - 1) * per_page
        end      = start + per_page
        qs       = qs[start:end]

        ser = AdSerializer(qs, many=True, context={"request": request})
        return Response({
            "results":  ser.data,
            "total":    total,
            "page":     page,
            "per_page": per_page,
            "has_more": end < total,
        }, status=200)

    # ── DELETE ────────────────────────────────────────────────────────────────
    if request.method == "DELETE":
        pk = request.query_params.get("id")

        ad = get_object_or_404(Ad, pk=pk, client=client)

        # ✅ CHANGE 1 — Block deletion once payment is involved
        UNDELETABLE = {'in_review', 'active', 'qc_review', 'report_review', 'completed'}
        if ad.status in UNDELETABLE:
            return Response(
                {"error": f"Cannot delete an ad with status '{ad.status}'. Contact support if you need assistance."},
                status=status.HTTP_400_BAD_REQUEST
            )

        # Delete the stored file first (works with S3/DigitalOcean Spaces via django-storages)
        if ad.file and ad.file.name:
            ad.file.delete(save=False)

        ad.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)

    # ── POST ──────────────────────────────────────────────────────────────────
    payload = {
        "ad_type":          request.data.get("ad_type"),
        "industries":       _coerce_list(request.data.get("industries")),
        "target_customers": _coerce_list(request.data.get("target_customers")),
        "duration":         request.data.get("duration"),
        "platform":         request.data.get("platform", "whatsapp"),
        "expected_reach":   request.data.get("expected_reach"),
        "need_editing":     request.data.get("need_editing"),
        "product_url":      request.data.get("product_url") or None,
    }

    file_obj = request.FILES.get("file")
    if file_obj:
        payload["file"] = file_obj

    platform = payload.get("platform", "whatsapp")
    if platform not in PRICE_TABLE:
        return Response(
            {"platform": [f"Invalid platform. Choose from: {list(PRICE_TABLE.keys())}"]},
            status=400
        )

    try:
        duration_int = int(payload.get("duration"))
    except (TypeError, ValueError):
        return Response({"duration": ["A valid duration is required (24 or 48)."]}, status=400)

    price = PRICE_TABLE[platform].get(duration_int)
    if price is None:
        return Response(
            {"duration": [f"Unsupported duration '{duration_int}'. Allowed: 24, 48."]},
            status=400
        )

    serializer = AdCreateSerializer(data=payload, context={"request": request})
    if not serializer.is_valid():
        return Response(serializer.errors, status=400)

    ad = serializer.save(client=client, price=price)

    return Response(
        {"id": ad.id, "price": ad.price, "message": "Ad created successfully."},
        status=201,
    )


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def get_pricing(request):
    """
    GET /ads/pricing/?platform=whatsapp&duration=24
    Returns price for given platform + duration combo.
    Returns full pricing table if no params given.
    """
    platform = request.query_params.get("platform")
    duration = request.query_params.get("duration")

    if not platform and not duration:
        return Response({
            "pricing": {
                p: {str(d): price for d, price in durations.items()}
                for p, durations in PRICE_TABLE.items()
            },
            "platforms": [
                {
                    "key": "whatsapp",
                    "label": "WhatsApp Status",
                    "description": "Shared directly on WhatsApp · Seen by real contacts"
                },
                {
                    "key": "instagram",
                    "label": "Instagram Stories",
                    "description": "Posted as Instagram Stories · Visible for 24 hours"
                },
                {
                    "key": "combo",
                    "label": "WhatsApp + Instagram",
                    "description": "Posted on both platforms · Maximum visibility"
                },
            ],
            "durations": [
                {
                    "value": 24,
                    "label": "1 Day",
                    "description": "Promoters post your ad for one full day"
                },
                {
                    "value": 48,
                    "label": "2 Days",
                    "description": "Promoters repost your ad on day 2 as well"
                },
            ]
        })

    if platform not in PRICE_TABLE:
        return Response(
            {"error": f"Invalid platform. Choose from: {list(PRICE_TABLE.keys())}"},
            status=400
        )

    try:
        duration_int = int(duration)
    except (TypeError, ValueError):
        return Response({"error": "Duration must be 24 or 48"}, status=400)

    price = PRICE_TABLE[platform].get(duration_int)
    if price is None:
        return Response({"error": "Duration must be 24 or 48"}, status=400)

    return Response({
        "platform": platform,
        "duration": duration_int,
        "price":    price,
    })