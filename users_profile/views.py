# views.py
from django.db import transaction
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework import status

from .models import Client, ClientProfile
from .serializers import (
    ClientReadSerializer,
    ClientProfileReadSerializer,
    ClientProfileWriteSerializer,
)


def _require_client(user):
    if not getattr(user, "is_client", False):
        return Response({"error": "Only client accounts can access this resource."}, status=403)


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def client_profile_status(request):
    maybe_err = _require_client(request.user)
    if maybe_err:
        return maybe_err

    try:
        client = Client.objects.get(user=request.user)
    except Client.DoesNotExist:
        return Response({"exists": False, "reason": "Client profile not found for user."}, status=200)

    exists = ClientProfile.objects.filter(client=client).exists()
    return Response({"exists": exists}, status=200)

@api_view(["GET", "POST", "PUT", "PATCH"])
@permission_classes([IsAuthenticated])
def client_profile_view(request):
    maybe_err = _require_client(request.user)
    if maybe_err:
        return maybe_err

    # resolve client row for this user
    try:
        client = Client.objects.get(user=request.user)
    except Client.DoesNotExist:
        return Response({"error": "Client row not found for user."}, status=404)

    if request.method == "GET":
        profile = ClientProfile.objects.filter(client=client).first()
        client_json  = ClientReadSerializer(client).data
        profile_json = ClientProfileReadSerializer(profile).data if profile else None
        return Response(
            {
                "client": client_json,
                "profile": profile_json,  
            },
            status=200,
        )

    profile = ClientProfile.objects.filter(client=client).first()
    partial = request.method in ("PATCH",)

    with transaction.atomic():
        serializer = ClientProfileWriteSerializer(
            instance=profile,
            data=request.data,
            partial=partial,
        )
        if not serializer.is_valid():
            return Response(serializer.errors, status=400)

        obj = serializer.save(client=client)

    client_json  = ClientReadSerializer(client).data
    profile_json = ClientProfileReadSerializer(obj).data
    return Response(
        {"client": client_json, "profile": profile_json},
        status=status.HTTP_201_CREATED if profile is None else status.HTTP_200_OK,
    )
