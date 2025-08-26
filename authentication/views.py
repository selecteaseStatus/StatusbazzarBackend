from rest_framework.decorators import api_view , permission_classes
from rest_framework.response import Response
from rest_framework import status
from .models import User, Promoter , Client
from django.core.exceptions import ObjectDoesNotExist
from rest_framework_simplejwt.tokens import RefreshToken
import requests
from django.core.cache import cache
from django.conf import settings
import random
from django.db import transaction , IntegrityError
from .serializers import ClientSerializer
from rest_framework.decorators import api_view
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import AllowAny
from django.core.mail import send_mail
from google.oauth2 import id_token
from google.auth.transport import requests as google_requests
from rest_framework.permissions import IsAuthenticated
import secrets

OTP_EXPIRE_SECONDS = 5 * 60 

@api_view(['POST'])
def promoter_login_email(request):
    email = request.data.get('email')
    if not email:
        return Response({'error': 'Email is required'}, status=status.HTTP_400_BAD_REQUEST)

    try:
        user = User.objects.get(email=email)
    except User.DoesNotExist:
        return Response({'error': 'User does not exist'}, status=status.HTTP_400_BAD_REQUEST)

    if not (user.is_promoter or user.is_client):
        return Response({'error': 'Incorrect user type'}, status=status.HTTP_400_BAD_REQUEST)

    code = f"{random.randint(100000, 999999)}"
    cache.set(f"otp_{email}", code, OTP_EXPIRE_SECONDS)

    # send email
    send_mail(
        subject   = "Your select ease Login OTP",       # e.g. "Your OTP Code"
        message   = f"Your one‑time password is {code}. It expires in 5 minutes.",
        from_email= settings.DEFAULT_FROM_EMAIL,
        recipient_list=[email],
        fail_silently=False,
    )
    return Response({'message': 'OTP sent to email'}, status=status.HTTP_200_OK)

@api_view(['POST'])
def verify_promoter_otp(request):
    email = request.data.get('email')
    otp   = request.data.get('otp')

    if not email or not otp:
        return Response({'error': 'Both email and otp are required'},
                        status=status.HTTP_400_BAD_REQUEST)

    try:
        user = User.objects.get(email=email)
    except User.DoesNotExist:
        return Response({'error': 'User does not exist'},
                        status=status.HTTP_400_BAD_REQUEST)

    cache_key = f"otp_{email}"
    stored = cache.get(cache_key)

    if stored is None:
        return Response({'error': 'OTP expired or not found'},
                        status=status.HTTP_400_BAD_REQUEST)

    if stored != str(otp):
        return Response({'error': 'Invalid OTP'},
                        status=status.HTTP_400_BAD_REQUEST)

    # OTP matches!
    cache.delete(cache_key)

    refresh = RefreshToken.for_user(user)
    if user.is_promoter:
        role = 'promoter'
    elif user.is_client:
        role = 'client'
    elif user.is_qc_user:
        role = 'qc_user'
    else:
        role = 'unknown'
    return Response({
        'message': 'OTP verified',
        'refresh': str(refresh),
        'access':  str(refresh.access_token),
        'user_type': role
    }, status=status.HTTP_200_OK)

@api_view(["POST"])
def send_whatsapp_otp(request):
    phone = request.data.get("phone")
    if not phone:
        return Response({"error": "phone required"}, status=status.HTTP_400_BAD_REQUEST)

    # 2) Generate & cache OTP keyed by email+phone
    otp = f"{random.randint(100000, 999999)}"
    cache_key = f"otp_{phone}"
    cache.set(cache_key, otp, timeout=600)  # 5 minutes

    # 3) Send via WhatsApp
    url = f"https://graph.facebook.com/v23.0/{settings.WHATSAPP_PHONE_NUMBER_ID}/messages"
    headers = {
        "Authorization": f"Bearer {settings.WHATSAPP_ACCESS_TOKEN}",
        "Content-Type": "application/json",
    }
    payload = {
        "messaging_product": "whatsapp",
        "to": phone,
        "type": "template",
        "template": {
            "name": "verification_withoutextra",
            "language": {"code": "en_US"},
            "components": [
                {
                "type": "body",
                "parameters": [
                    {
                    "type": "text",
                    "text": f'{otp}'
                    }
                ]
                },
                {
                "type": "button",
                "sub_type": "url",
                "index": 0,
                "parameters": [
                    {
                    "type": "text",
                    "text": f'{otp}'
                    }
                ]
                }
            ]
        }
    }
    resp = requests.post(url, headers=headers, json=payload)
    if resp.status_code == 200:
        return Response({"status": "OTP sent"}, status=status.HTTP_200_OK)
    return Response(resp.json(), status=resp.status_code)


@api_view(["POST"])
def verify_whatsapp_otp(request):
    email = request.data.get("email")
    phone = request.data.get("phone")
    otp   = request.data.get("otp")
    if not email or not phone or not otp:
        return Response(
            {"error": "email, phone and otp required"},
            status=status.HTTP_400_BAD_REQUEST
        )

    cache_key = f"otp_{phone}"
    real_otp = cache.get(cache_key)
    if not real_otp:
        return Response(
            {"error": "OTP expired or not sent"},
            status=status.HTTP_400_BAD_REQUEST
        )
    if otp != real_otp:
        return Response(
            {"error": "Invalid OTP"},
            status=status.HTTP_400_BAD_REQUEST
        )

    with transaction.atomic():
        user, user_created = User.objects.get_or_create(
            email=email,
            defaults={"is_promoter": True}
        )
        if user_created:
            user.set_unusable_password()
            user.save()

        promoter, promo_created = Promoter.objects.get_or_create(
            user=user,
            defaults={"whatsapp_number": phone}
        )

        promoter.whatsapp_number = phone
        promoter.save()

    refresh = RefreshToken.for_user(user)
    access  = refresh.access_token
    cache.delete(cache_key)

    if user.is_promoter:
        role = 'promoter'
    elif user.is_client:
        role = 'client'
    elif user.is_qc_user:
        role = 'qc_user'
    else:
        role = 'unknown'

    return Response({
        "status":  "verified",
        "refresh": str(refresh),
        "access":  str(access),
        'user_type': role
    }, status=status.HTTP_200_OK)

import json
from django.utils import timezone


OTP_EXPIRE_SECONDS = getattr(settings, "OTP_EXPIRE_SECONDS", 300)  # 5 min
OTP_NS_SIGNUP = "otp:client_signup"     # namespace for keys
DATA_NS_SIGNUP = "otp:client_signup:data"

def _normalize_code(v):
    if v is None:
        return None
    if isinstance(v, (bytes, bytearray)):
        v = v.decode("utf-8", errors="ignore")
    return "".join(ch for ch in str(v) if ch.isdigit()).zfill(6)  # keep leading zeros

@api_view(["POST"])
@permission_classes([AllowAny])
def client_profile(request):
    email = (request.data.get("email") or "").strip().lower()
    if not email:
        return Response({"error": "Email is required."}, status=400)

    try:
        existing = User.objects.get(email=email)
        if existing.is_client:
            return Response({"error": "Account already exists. Please log in."}, status=409)
    except User.DoesNotExist:
        pass

    code = f"{secrets.randbelow(1_000_000):06d}"

    key_otp  = f"{OTP_NS_SIGNUP}:{email}"
    key_data = f"{DATA_NS_SIGNUP}:{email}"

    cache.set(key_otp, code, OTP_EXPIRE_SECONDS)
    cache.set(key_data, json.dumps({
        "email": email,
        "business":      (request.data.get("business") or "").strip(),
        "business_size": (request.data.get("business_size") or "").strip(),
        "phone_number":  (request.data.get("phone_number") or "").strip(),
        "whatsapp":      bool(request.data.get("whatsapp", False)),
        "ts": timezone.now().isoformat(),
    }), OTP_EXPIRE_SECONDS)

    send_mail(
        subject="Your SelectEase signup OTP",
        message=f"Your one-time password is {code}. It expires in {OTP_EXPIRE_SECONDS//60} minutes.",
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[email],
        fail_silently=False,
    )
    return Response({"message": "OTP sent to email"}, status=200)

import hmac
@api_view(["POST"])
@permission_classes([AllowAny])
def client_signup_verify_otp(request):
    email = (request.data.get("email") or "").strip().lower()
    otp   = _normalize_code(request.data.get("otp"))

    if not email or not otp or len(otp) != 6:
        return Response({"error": "Email and a 6-digit otp are required."}, status=400)

    key_otp  = f"{OTP_NS_SIGNUP}:{email}"
    key_data = f"{DATA_NS_SIGNUP}:{email}"

    cached = _normalize_code(cache.get(key_otp))
    if not cached:
        return Response({"error": "OTP expired or not requested."}, status=400)

    # constant-time compare
    if not hmac.compare_digest(cached, otp):
        return Response({"error": "Invalid OTP."}, status=400)

    raw = cache.get(key_data)
    pending = json.loads(raw) if raw else {}
    business      = pending.get("business")      or (request.data.get("business") or "").strip()
    business_size = pending.get("business_size") or (request.data.get("business_size") or "").strip()
    phone_number  = pending.get("phone_number")  or (request.data.get("phone_number") or "").strip()
    whatsapp      = pending.get("whatsapp")
    if whatsapp is None:
        whatsapp = bool(request.data.get("whatsapp", False))

    # consume OTP
    cache.delete(key_otp)
    cache.delete(key_data)

    try:
        with transaction.atomic():
            user, user_created = User.objects.get_or_create(
                email=email,
                defaults={"is_client": True},
            )
            if not user.is_client:
                user.is_client = True
                user.save(update_fields=["is_client"])

            client, client_created = Client.objects.update_or_create(
                user=user,
                defaults={
                    "business":      business,
                    "business_size": business_size,
                    "phone_number":  phone_number,
                    "whatsapp":      bool(whatsapp),
                },
            )
    except IntegrityError:
        return Response({"error": "A user with that email already exists."}, status=400)
    except Exception as exc:
        return Response({"error": f"Failed to save client profile: {exc}"}, status=500)

    refresh = RefreshToken.for_user(user)
    access  = refresh.access_token

    data = {
        **ClientSerializer(client).data,
        "refresh": str(refresh),
        "access":  str(access),
        "user_type": "client",
    }
    return Response(data, status=201 if (user_created or client_created) else 200)

@api_view(['POST'])
def google_login(request):
    token = request.data.get('id_token')
    if not token:
        return Response({'error': 'ID token required'}, status=status.HTTP_400_BAD_REQUEST)

    # 1) Verify the token with Google
    try:
        idinfo = id_token.verify_oauth2_token(
            token,
            google_requests.Request(),
            settings.GOOGLE_CLIENT_ID
        )
    except ValueError:
        return Response({'error': 'Invalid ID token'}, status=status.HTTP_400_BAD_REQUEST)

    email    = idinfo['email']
    verified = idinfo.get('email_verified', False)
    if not verified:
        return Response({'error': 'Email not verified'}, status=status.HTTP_400_BAD_REQUEST)

    # 2) Try to look up existing user, but do NOT auto‑create
    try:
        user = User.objects.get(email=email)
    except User.DoesNotExist:
        return Response({'error': 'User does not exist'}, status=status.HTTP_400_BAD_REQUEST)

    # 3) Mark them verified if they weren’t
    if not user.verified:
        user.verified = True
        user.save(update_fields=['verified'])

    refresh = RefreshToken.for_user(user)
    return Response({
        'access':    str(refresh.access_token),
        'refresh':   str(refresh),
        'user_type': 'promoter' if user.is_promoter else
                     'client'   if user.is_client   else
                     'promoter'
    }, status=status.HTTP_200_OK)

@api_view(['GET'])
@permission_classes([IsAuthenticated])  # Allow unauthenticated access for health check
def verified(request):
        user = request.user
        if not user.verified:
            return Response({
                'status': 'unverified',
                'email': user.email
            }, status=status.HTTP_200_OK)
        return Response({
            'status': 'verified',
            'email': user.email
        }, status=status.HTTP_200_OK)