from cashfree_pg.models.create_order_request import CreateOrderRequest
from cashfree_pg.api_client import Cashfree
from cashfree_pg.models.customer_details import CustomerDetails
from cashfree_pg.models.order_meta import OrderMeta
from django.views.decorators.csrf import csrf_exempt
from rest_framework.decorators import api_view, permission_classes , parser_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework import status
from django.shortcuts import get_object_or_404
from django.conf import settings
from decimal import Decimal
from rest_framework.parsers import JSONParser
from ads.models import Ad
from .models import Payment
import json
from authentication.models import Client
from ads.models import Ad
import uuid
from ads.tasks import review_window_expired, _duration
from ads.moderation import run_content_moderation
from django.utils import timezone
from django.contrib.admin.views.decorators import staff_member_required
from django.http import HttpResponseRedirect
from django.contrib import messages
import requests as http_requests
from django.urls import reverse 

Cashfree.XClientId = 'TEST1019380310d86852b0bdbf1dd78330839101'
Cashfree.XClientSecret = 'cfsk_ma_test_8f3762deff27fa326aeea3640c6312e3_69ea47c3'
Cashfree.XEnvironment = Cashfree.SANDBOX
x_api_version = "2025-01-01"

@api_view(['POST'])
@permission_classes([IsAuthenticated])
def create_order(request):
    body = request.data
    ad_id = body.get("ad_id")
    currency = body.get('currency', 'INR')
    order_id = f"SB_{uuid.uuid4().hex[:12]}"

    # ✅ Ensure float — Cashfree rejects string amounts
    try:
        order_amount = float(body.get('order_amount'))
    except (TypeError, ValueError):
        return Response({"error": "Invalid order_amount"}, status=400)

    if not ad_id or not order_amount:
        return Response({"error": "ad_id and order_amount are required"}, status=400)

    try:
        client = Client.objects.get(user=request.user)
        customer_phone = client.phone_number[-10:]
    except Client.DoesNotExist:
        return Response({"error": "Client profile not found"}, status=400)

    customer_details = CustomerDetails(
        customer_id=f"cust_{request.user.id}",  # ✅ Remove ad_id — simpler, avoids conflicts
        customer_phone=customer_phone
    )
    order_meta = OrderMeta(
        return_url=f"http://localhost:8000/payments/success/?order_id={order_id}"
    )
    create_order_request = CreateOrderRequest(
        order_id=order_id,
        order_amount=order_amount,  # now a float
        order_currency=currency,
        customer_details=customer_details,
        order_meta=order_meta
    )

    try:
        api_response = Cashfree().PGCreateOrder(x_api_version, create_order_request, None, None)

        if api_response.status_code == 200:
            ad = Ad.objects.filter(id=ad_id).first()
            Payment.objects.create(
                user=request.user,
                ad=ad,
                order_id=order_id,
                cf_order_id=api_response.data.cf_order_id,
                amount=order_amount,
                currency=currency,
                status="CREATED",
                payment_session_id=api_response.data.payment_session_id,
            )

            return Response({
                "success": True,
                "data": {
                    "cf_order_id": api_response.data.cf_order_id,
                    "order_id": order_id,
                    "order_amount": api_response.data.order_amount,
                    "order_currency": api_response.data.order_currency,
                    "payment_session_id": api_response.data.payment_session_id,
                },
                "message": "Order created successfully"
            })
        else:
            print(f"Cashfree order creation failed: {api_response.status_code} {api_response.data}")
            return Response({"success": False, "message": "Order creation failed"}, status=400)

    except Exception as e:
        print(f"create_order exception: {e}")
        return Response({"success": False, "message": str(e)}, status=500)
    
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def verify_order(request):
    ad_id = request.data.get("ad_id")
    order_id = request.data.get("order_id")

    if not order_id or not ad_id:
        return Response({"detail": "order_id and ad_id required"}, status=400)

    try:
        api_res = Cashfree().PGFetchOrder(x_api_version, order_id, None)
        if api_res.status_code != 200:
            return Response({"paid": False}, status=400)

        order_status = getattr(api_res.data, "order_status", None)
        paid = order_status == "PAID"

        if paid:
            ad = Ad.objects.filter(id=ad_id).first()
            if ad and ad.status != 'in_review':  # idempotent guard
                ad.payment_completed = True
                ad.status            = 'in_review'
                ad.paid_at           = timezone.now()
                ad.moderation_status = 'pending'
                ad.save(update_fields=[
                    'payment_completed', 'status', 
                    'paid_at', 'moderation_status', 'updated_at'
                ])

                run_content_moderation.delay(ad.id)
                
                review_countdown = _duration(getattr(settings, 'AD_REVIEW_HOURS', 3))
                review_window_expired.apply_async(args=[ad.id], countdown=review_countdown)
                
                print(f"[Payment] Ad {ad.id} → in_review, moderation + safety net scheduled")
            # Update transaction record
            payment_record = Payment.objects.filter(order_id=order_id).first()
            payment_method_type = None
            try:
                payments_res = Cashfree().PGOrderFetchPayments(x_api_version, order_id, None)
                if payments_res.status_code == 200 and payments_res.data:
                    payment_method_type = getattr(payments_res.data[0], 'payment_group', None)
            except:
                pass

            if payment_record:
                payment_record.status = "PAID"
                payment_record.payment_method = payment_method_type
                payment_record.save()

        return Response({"paid": paid, "order_status": order_status})
    except Exception as e:
        return Response({"paid": False, "message": str(e)}, status=500)
    
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def transaction_history(request):
    payments = Payment.objects.filter(user=request.user).select_related('ad')
    
    data = [
        {
            "order_id": p.order_id,
            "amount": float(p.amount),
            "currency": p.currency,
            "status": p.status,
            "payment_method": p.payment_method,
            "ad_type": p.ad.ad_type if p.ad else None,
            "ad_id": p.ad.id if p.ad else None,
            "created_at": p.created_at.strftime("%d %b %Y, %I:%M %p"),
        }
        for p in payments
    ]
    
    return Response({"transactions": data, "total": len(data)})

@api_view(['GET'])
@permission_classes([IsAuthenticated])
def payment_success(request):
    order_id = request.GET.get('order_id', None)
    status = request.GET.get('status', 'unknown')  # Cashfree might send a 'status' parameter

    if order_id:
        # You can fetch and verify the order in your database here, or call Cashfree's API
        return Response({
            "message": f"Payment for order {order_id} was {status}. Thank you!"
        })
    else:
        return Response({
            "message": "Invalid request. No order ID provided."
        }, status=400)
    

@staff_member_required
def initiate_refund(request, ad_id):
    from ads.models import Ad
    from .models import Payment

    ad = get_object_or_404(Ad, id=ad_id)

    if not ad.payment_completed:
        messages.error(request, f"Ad #{ad_id} was never paid — no refund applicable.")
        return HttpResponseRedirect(request.META.get("HTTP_REFERER", "/admin/"))

    if ad.refund_status in ("pending", "processed"):
        messages.warning(request, f"Ad #{ad_id} refund already {ad.refund_status}.")
        return HttpResponseRedirect(request.META.get("HTTP_REFERER", "/admin/"))

    payment = Payment.objects.filter(ad=ad, status="PAID").order_by("-created_at").first()
    if not payment:
        messages.error(request, f"No PAID payment record found for Ad #{ad_id}.")
        return HttpResponseRedirect(request.META.get("HTTP_REFERER", "/admin/"))

    refund_id = f"refund_{payment.order_id}"
    url = f"https://sandbox.cashfree.com/pg/orders/{payment.order_id}/refunds"
    payload = {
        "refund_amount": float(payment.amount),
        "refund_id": refund_id,
        "refund_note": f"Ad #{ad_id} rejected — full refund",
        "refund_speed": "STANDARD",
    }
    headers = {
        "x-api-version": "2025-01-01",
        "x-client-id": Cashfree.XClientId,
        "x-client-secret": Cashfree.XClientSecret,
        "Content-Type": "application/json",
    }

    try:
        resp = http_requests.post(url, json=payload, headers=headers, timeout=10)
        data = resp.json()

        if resp.status_code in (200, 201):
            # Set refund fields first
            ad.refund_status = "pending"
            ad.refund_amount = int(payment.amount)
            ad.refund_reason = "Ad rejected by team"
            ad.save(update_fields=["refund_status", "refund_amount", "refund_reason", "updated_at"])

            # Move to closed — apply_status_transition does its own ad.save()
            # refund fields are already persisted above so no risk of overwrite
            from ads.admin import apply_status_transition
            apply_status_transition(ad, "closed")

            payment.status = "REFUND_INITIATED"
            payment.save(update_fields=["status"])

            messages.success(
                request,
                f"Refund initiated for Ad #{ad_id} — ₹{payment.amount}. Ad moved to Closed."
            )
            # ✅ Redirect to Closed Ads list, not back to Rejected Ads
            return HttpResponseRedirect(reverse("admin:ads_closedad_changelist"))

        else:
            error_msg = data.get("message", str(data))
            messages.error(request, f"Cashfree refund failed for Ad #{ad_id}: {error_msg}")

    except Exception as e:
        messages.error(request, f"Refund error for Ad #{ad_id}: {str(e)}")

    # Only failed cases fall through to here
    return HttpResponseRedirect(request.META.get("HTTP_REFERER", "/admin/"))


@staff_member_required
def check_refund_status(request, ad_id):
    from ads.models import Ad
    from .models import Payment

    ad = get_object_or_404(Ad, id=ad_id)

    if ad.refund_status not in ("pending",):
        messages.warning(request, f"Ad #{ad_id} refund is already '{ad.refund_status}' — nothing to check.")
        return HttpResponseRedirect(reverse("admin:ads_closedad_changelist"))

    payment = Payment.objects.filter(ad=ad, status="REFUND_INITIATED").order_by("-created_at").first()
    if not payment:
        messages.error(request, f"No REFUND_INITIATED payment record found for Ad #{ad_id}.")
        return HttpResponseRedirect(reverse("admin:ads_closedad_changelist"))

    refund_id = f"refund_{payment.order_id}"
    url = f"https://sandbox.cashfree.com/pg/orders/{payment.order_id}/refunds/{refund_id}"
    headers = {
        "x-api-version": "2025-01-01",
        "x-client-id": Cashfree.XClientId,
        "x-client-secret": Cashfree.XClientSecret,
    }

    try:
        resp = http_requests.get(url, headers=headers, timeout=10)
        data = resp.json()

        if resp.status_code == 200:
            cf_refund_status = data.get("refund_status", "")  # PENDING, SUCCESS, CANCELLED, ONHOLD

            if cf_refund_status == "SUCCESS":
                ad.refund_status = "processed"
                ad.refunded_at = timezone.now()
                ad.save(update_fields=["refund_status", "refunded_at", "updated_at"])

                payment.status = "REFUNDED"
                payment.save(update_fields=["status"])

                messages.success(request, f"Ad #{ad_id} refund confirmed as processed by Cashfree ✅")

            elif cf_refund_status == "CANCELLED":
                ad.refund_status = "failed"
                ad.save(update_fields=["refund_status", "updated_at"])

                messages.error(request, f"Ad #{ad_id} refund was CANCELLED by Cashfree ❌")

            elif cf_refund_status == "ONHOLD":
                messages.warning(request, f"Ad #{ad_id} refund is ON HOLD at Cashfree — contact support.")

            else:
                # Still PENDING on Cashfree's side
                messages.info(request, f"Ad #{ad_id} refund still pending at Cashfree (status: {cf_refund_status}).")

        else:
            error_msg = data.get("message", str(data))
            messages.error(request, f"Cashfree status check failed: {error_msg}")

    except Exception as e:
        messages.error(request, f"Error checking refund status: {str(e)}")

    return HttpResponseRedirect(reverse("admin:ads_closedad_changelist"))