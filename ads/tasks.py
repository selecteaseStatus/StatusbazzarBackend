"""
Celery tasks for the ad lifecycle.

Strict policy:
- Only activate when moderation explicitly passed
- Never auto-approve pending or nudity-flagged ads
- Review window expiry sends unresolved ads to human review
"""

from celery import shared_task
from django.utils import timezone
from django.conf import settings
from django.db import transaction


def _duration(hours: int) -> int:
    if getattr(settings, "CELERY_TEST_MODE", False):
        print(f"[DEBUG] _duration({hours}) -> {hours}s (TEST MODE)")
        return hours

    result = hours * 3600
    print(f"[DEBUG] _duration({hours}) -> {result}s (PRODUCTION)")
    return result


@shared_task(bind=True, max_retries=3, default_retry_delay=10)
def auto_approve_ad(self, ad_id: int):
    from .models import Ad

    print(f"[AUTO_APPROVE_STRICT] called for Ad {ad_id}")
    countdown = None

    try:
        with transaction.atomic():
            ad = Ad.objects.select_for_update().get(id=ad_id)

            print(
                f"[AUTO_APPROVE_STRICT] status={ad.status} "
                f"moderation_status={ad.moderation_status} "
                f"nsfw_cleared={ad.nsfw_cleared} "
                f"auto_review_passed={ad.auto_review_passed}"
            )

            if ad.status != "in_review":
                print(f"[AUTO_APPROVE_STRICT] Ad {ad_id} is '{ad.status}', skipping")
                return

            if ad.moderation_status == "auto_rejected":
                ad.status = "rejected"
                if not ad.rejection_reason:
                    ad.rejection_reason = "auto_rejected_without_reason"
                ad.save(update_fields=["status", "rejection_reason", "updated_at"])
                print(f"[AUTO_APPROVE_STRICT] Ad {ad_id} -> rejected")
                return

            if ad.moderation_status == "needs_human_review":
                print(f"[AUTO_APPROVE_STRICT] Ad {ad_id} needs human review; not activating")
                return

            if ad.moderation_status != "passed":
                print(f"[AUTO_APPROVE_STRICT] Ad {ad_id} moderation not passed; not activating")
                return

            if not ad.nsfw_cleared or not ad.auto_review_passed:
                print(f"[AUTO_APPROVE_STRICT] Ad {ad_id} pass flags incomplete; not activating")
                return

            ad.status = "active"
            ad.activated_at = timezone.now()
            ad.save(update_fields=["status", "activated_at", "updated_at"])
            countdown = _duration(ad.duration)
            print(f"[AUTO_APPROVE_STRICT] Ad {ad_id} -> active at {ad.activated_at}")

    except Ad.DoesNotExist:
        print(f"[AUTO_APPROVE_STRICT] Ad {ad_id} not found")
        return

    if countdown is not None:
        schedule_campaign_expiry.apply_async(args=[ad_id], countdown=countdown)
        print(f"[AUTO_APPROVE_STRICT] Ad {ad_id} expiry scheduled in {countdown}s")


@shared_task
def schedule_campaign_expiry(ad_id: int):
    from .models import Ad

    try:
        ad = Ad.objects.get(id=ad_id)
    except Ad.DoesNotExist:
        print(f"[CAMPAIGN_EXPIRY] Ad {ad_id} not found")
        return

    if ad.status != "active":
        print(f"[CAMPAIGN_EXPIRY] Ad {ad_id} is '{ad.status}', skipping expiry")
        return

    ad.status = "qc_review"
    ad.save(update_fields=["status", "updated_at"])
    print(f"[CAMPAIGN_EXPIRY] Ad {ad_id} campaign ended -> qc_review")


@shared_task
def review_window_expired(ad_id: int):
    from .models import Ad
    from .moderation import _notify_admin

    try:
        with transaction.atomic():
            ad = Ad.objects.select_for_update().get(id=ad_id)

            print(
                f"[REVIEW_WINDOW_STRICT] Ad {ad_id} status={ad.status} "
                f"moderation_status={ad.moderation_status} "
                f"nsfw_cleared={ad.nsfw_cleared} "
                f"auto_review_passed={ad.auto_review_passed}"
            )

            if ad.status != "in_review":
                print(f"[REVIEW_WINDOW_STRICT] Ad {ad_id} already resolved")
                return

            if ad.moderation_status == "auto_rejected":
                ad.status = "rejected"
                if not ad.rejection_reason:
                    ad.rejection_reason = "auto_rejected_without_reason"
                ad.save(update_fields=["status", "rejection_reason", "updated_at"])
                print(f"[REVIEW_WINDOW_STRICT] Ad {ad_id} -> rejected")
                return

            if (
                ad.moderation_status == "passed"
                and ad.nsfw_cleared
                and ad.auto_review_passed
            ):
                ad.status = "active"
                ad.activated_at = timezone.now()
                ad.save(update_fields=["status", "activated_at", "updated_at"])
                countdown = _duration(ad.duration)
                schedule_campaign_expiry.apply_async(args=[ad_id], countdown=countdown)
                print(f"[REVIEW_WINDOW_STRICT] Ad {ad_id} passed earlier -> active")
                return

            ad.moderation_status = "needs_human_review"
            if not ad.rejection_reason:
                ad.rejection_reason = "review_window_expired_before_safe_approval"
            ad.save(update_fields=["moderation_status", "rejection_reason", "updated_at"])
            print(f"[REVIEW_WINDOW_STRICT] Ad {ad_id} moved to needs_human_review")

        _notify_admin(ad)

    except Ad.DoesNotExist:
        print(f"[REVIEW_WINDOW_STRICT] Ad {ad_id} not found")
        return


@shared_task
def retrigger_moderation(ad_id: int):
    from .models import Ad
    from .moderation import run_content_moderation

    try:
        with transaction.atomic():
            ad = Ad.objects.select_for_update().get(id=ad_id)

            if ad.status not in ("in_review", "rejected"):
                print(f"[RETRIGGER] Ad {ad_id} status={ad.status}, cannot retrigger")
                return

            ad.status = "in_review"
            ad.nsfw_cleared = False
            ad.auto_review_passed = False
            ad.moderation_status = "pending"
            ad.rejection_reason = None
            ad.activated_at = None
            ad.save(update_fields=[
                "status",
                "nsfw_cleared",
                "auto_review_passed",
                "moderation_status",
                "rejection_reason",
                "activated_at",
                "updated_at",
            ])

    except Ad.DoesNotExist:
        print(f"[RETRIGGER] Ad {ad_id} not found")
        return

    run_content_moderation.delay(ad_id)
    print(f"[RETRIGGER] Ad {ad_id} moderation retriggered")