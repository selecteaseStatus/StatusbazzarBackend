import json
from rest_framework.decorators import api_view, permission_classes, parser_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.parsers import MultiPartParser, FormParser, JSONParser
from rest_framework.response import Response
from rest_framework import status

from .models import Client, Ad
from .serializers import AdCreateSerializer

def _coerce_list(value):
    """
    Accept list | JSON string | CSV string.
    Useful when sending multipart from React Native.
    """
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

@api_view(["POST"])
@permission_classes([IsAuthenticated])
@parser_classes([MultiPartParser, FormParser, JSONParser])
def create_ad(request):
    """
    POST /ads/  (multipart or JSON)
    Creates an Ad for the authenticated user.
    Requires the user to be a client.
    """
    user = request.user

    # must be a client
    if not getattr(user, "is_client", False):
        return Response(
            {"error": "Only client accounts can create ads."},
            status=status.HTTP_403_FORBIDDEN,
        )

    try:
        client = Client.objects.get(user=user)
    except Client.DoesNotExist:
        return Response(
            {"error": "Client profile not found."},
            status=status.HTTP_403_FORBIDDEN,
        )

    data = request.data.copy()

    # ensure arrays are proper lists (handles multipart)
    data["industries"] = _coerce_list(data.get("industries"))
    data["target_customers"] = _coerce_list(data.get("target_customers"))

    # ignore any spoofed client value from the body
    if "client" in data:
        data.pop("client", None)

    serializer = AdCreateSerializer(
        data=data,
        context={"request": request, "client": client},
    )
    if serializer.is_valid():
        ad = serializer.save()
        # minimal response; include id so client can navigate
        return Response(
            {"id": ad.id, "message": "Ad created successfully."},
            status=status.HTTP_201_CREATED,
        )
    return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
