from django import forms
from django.contrib import admin
from django.utils import timezone
from types import MethodType
from django.contrib.admin import AdminSite
from django.db.models import Count
from django.utils.html import format_html

from .models import (
    Ad,
    AdSelection,
    DraftAd,
    InReviewAd,
    ActiveAd,
    QCReviewAd,
    ReportReviewAd,
    CompletedAd,
    RejectedAd,
    ClosedAd,
)
from .tasks import schedule_campaign_expiry, _duration


NEXT_STAGE = {
    "draft": "in_review",
    "in_review": "active",
    "active": "qc_review",
    "qc_review": "report_review",
    "report_review": "completed",
}

PREV_STAGE = {
    "in_review": "draft",
    "active": "in_review",
    "qc_review": "active",
    "report_review": "qc_review",
    "completed": "report_review",
    "rejected": "in_review",
}


def allowed_transitions_for(status_value: str):
    choices = []
    if status_value in NEXT_STAGE:
        nxt = NEXT_STAGE[status_value]
        choices.append((nxt, f"Move to {nxt}"))
    if status_value in PREV_STAGE:
        prv = PREV_STAGE[status_value]
        choices.append((prv, f"Move to {prv}"))
    if status_value in {"draft", "in_review", "active", "qc_review", "report_review"}:
        choices.append(("rejected", "Move to rejected"))
    if status_value in {"rejected", "report_review", "completed"}:
        choices.append(("closed", "Move to closed"))
    return choices


def apply_status_transition(ad: Ad, new_status: str):
    old_status = ad.status
    now = timezone.now()
    if old_status == new_status:
        return False
    ad.status = new_status
    if new_status == "active":
        if not ad.activated_at:
            ad.activated_at = now
        if not ad.nsfw_cleared:
            ad.nsfw_cleared = True
        if not ad.auto_review_passed:
            ad.auto_review_passed = True
        if ad.moderation_status != "passed":
            ad.moderation_status = "passed"
    if new_status == "rejected":
        if not ad.rejection_reason:
            ad.rejection_reason = f"manually_rejected_from_{old_status}"
        if ad.moderation_status != "auto_rejected":
            ad.moderation_status = "auto_rejected"
    if new_status == "closed":
        if not ad.rejection_reason:
            ad.rejection_reason = f"closed_from_{old_status}"
    ad.save()
    if new_status == "active":
        schedule_campaign_expiry.apply_async(
            args=[ad.id],
            countdown=_duration(ad.duration),
        )
    return True


class AdWorkflowAdminForm(forms.ModelForm):
    transition_to = forms.ChoiceField(
        required=False,
        label="Workflow action",
        choices=[],
        help_text="Choose a lifecycle transition and save.",
    )

    class Meta:
        model = Ad
        fields = "__all__"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        instance = self.instance
        if instance and instance.pk:
            self.fields["transition_to"].choices = [("", "---------")] + allowed_transitions_for(instance.status)
        else:
            self.fields["transition_to"].choices = [("", "---------")]


class BaseStageAdAdmin(admin.ModelAdmin):
    form = AdWorkflowAdminForm
    list_display = (
        "id",
        "client",
        "ad_type",
        "status",
        "duration",
        "price",
        "payment_completed",
        "moderation_status",
        "created_at",
    )
    search_fields = ("client__user__email", "client__business")
    readonly_fields = ("id", "created_at", "updated_at", "activated_at")
    ordering = ("-created_at",)
    actions = ["move_to_next_stage", "move_to_previous_stage", "mark_rejected", "mark_closed"]

    stage_status = None

    def get_queryset(self, request):
        qs = super().get_queryset(request)
        if self.stage_status:
            qs = qs.filter(status=self.stage_status)
        return qs

    def save_model(self, request, obj, form, change):
        transition_to = form.cleaned_data.get("transition_to")
        if transition_to:
            apply_status_transition(obj, transition_to)
        else:
            super().save_model(request, obj, form, change)

    @admin.action(description="Move selected ads to next stage")
    def move_to_next_stage(self, request, queryset):
        moved = 0
        for ad in queryset:
            nxt = NEXT_STAGE.get(ad.status)
            if nxt and apply_status_transition(ad, nxt):
                moved += 1
        self.message_user(request, f"{moved} ad(s) moved to next stage.")

    @admin.action(description="Move selected ads to previous stage")
    def move_to_previous_stage(self, request, queryset):
        moved = 0
        for ad in queryset:
            prv = PREV_STAGE.get(ad.status)
            if prv and apply_status_transition(ad, prv):
                moved += 1
        self.message_user(request, f"{moved} ad(s) moved to previous stage.")

    @admin.action(description="Reject selected ads")
    def mark_rejected(self, request, queryset):
        moved = 0
        for ad in queryset:
            if apply_status_transition(ad, "rejected"):
                moved += 1
        self.message_user(request, f"{moved} ad(s) moved to rejected.")

    @admin.action(description="Close selected ads")
    def mark_closed(self, request, queryset):
        moved = 0
        for ad in queryset:
            if apply_status_transition(ad, "closed"):
                moved += 1
        self.message_user(request, f"{moved} ad(s) moved to closed.")


@admin.register(DraftAd)
class DraftAdAdmin(BaseStageAdAdmin):
    stage_status = "draft"


@admin.register(InReviewAd)
class InReviewAdAdmin(BaseStageAdAdmin):
    stage_status = "in_review"


@admin.register(ActiveAd)
class ActiveAdAdmin(BaseStageAdAdmin):
    stage_status = "active"


@admin.register(QCReviewAd)
class QCReviewAdAdmin(BaseStageAdAdmin):
    stage_status = "qc_review"


@admin.register(ReportReviewAd)
class ReportReviewAdAdmin(BaseStageAdAdmin):
    stage_status = "report_review"


@admin.register(CompletedAd)
class CompletedAdAdmin(BaseStageAdAdmin):
    stage_status = "completed"


@admin.register(RejectedAd)
class RejectedAdAdmin(BaseStageAdAdmin):
    stage_status = "rejected"
    list_display = BaseStageAdAdmin.list_display + ("refund_status", "refund_button",)

    @admin.display(description="Refund")
    def refund_button(self, obj):
        if not obj.payment_completed:
            return format_html(
                '<span style="color:#9ca3af;font-size:12px;">Not paid</span>'
            )
        if obj.refund_status == "processed":
            return format_html(
                '<span style="color:#10b981;font-size:12px;font-weight:600;">✓ Refunded</span>'
            )
        if obj.refund_status == "pending":
            return format_html(
                '<span style="color:#f59e0b;font-size:12px;font-weight:600;">⏳ Pending</span>'
            )
        return format_html(
            '<a href="/payments/refund/{}/" '
            'style="display:inline-block;padding:4px 12px;border-radius:4px;'
            'background:#ef4444;color:#fff;font-size:12px;font-weight:600;'
            'text-decoration:none;" '
            'onclick="return confirm(\'Initiate full refund for Ad #{}?\')">Refund</a>',
            obj.id, obj.id,
        )


@admin.register(ClosedAd)
class ClosedAdAdmin(BaseStageAdAdmin):
    stage_status = "closed"
    list_display = BaseStageAdAdmin.list_display + ("refund_status", "closure_reason_display", "refund_check_button",)

    @admin.display(description="Closure Type")
    def closure_reason_display(self, obj):
        if obj.refund_status == "processed":
            return format_html(
                '<span style="color:#10b981;font-size:12px;font-weight:600;">✅ Refunded & Closed</span>'
            )
        if obj.refund_status == "pending":
            return format_html(
                '<span style="color:#f59e0b;font-size:12px;font-weight:600;">⏳ Refund Initiated</span>'
            )
        if obj.refund_status == "failed":
            return format_html(
                '<span style="color:#ef4444;font-size:12px;font-weight:600;">❌ Refund Failed</span>'
            )
        reason = obj.rejection_reason or ""
        if "report_review" in reason:
            return format_html(
                '<span style="color:#8b5cf6;font-size:12px;font-weight:600;">🙅 Client Rejected Report</span>'
            )
        return format_html(
            '<span style="color:#6b7280;font-size:12px;">🔒 Manually Closed</span>'
        )

    @admin.display(description="Refund Check")
    def refund_check_button(self, obj):
        # Only show for ads with a pending refund
        if obj.refund_status != "pending":
            return format_html('<span style="color:#d1d5db;font-size:12px;">—</span>')
        return format_html(
            '<a href="/payments/refund/{}/check/" '
            'style="display:inline-block;padding:4px 10px;border-radius:4px;'
            'background:#6366f1;color:#fff;font-size:12px;font-weight:600;'
            'text-decoration:none;" '
            'onclick="return confirm(\'Check refund status with Cashfree for Ad #{}?\')">Check Status</a>',
            obj.id, obj.id,
        )

@admin.register(AdSelection)
class AdSelectionAdmin(admin.ModelAdmin):
    list_display = ("id", "ad", "client", "promoter")
    search_fields = ("client__user__email", "promoter__user__email")


# ─────────────────────────────────────────────────────────────────────────────
# Custom app list — injects per-status counts into sidebar model entries
# ─────────────────────────────────────────────────────────────────────────────

ADS_MODEL_ORDER = {
    "Draft Ads":         1,
    "Ads In Review":     2,
    "Active Ads":        3,
    "QC Review Ads":     4,
    "Report Review Ads": 5,
    "Completed Ads":     6,
    "Rejected Ads":      7,
    "Closed Ads":        8,
    "Ad Selections":     9,
}

# Maps the model's verbose_name_plural → ad status value
STATUS_FOR_MODEL = {
    "Draft Ads":         "draft",
    "Ads In Review":     "in_review",
    "Active Ads":        "active",
    "QC Review Ads":     "qc_review",
    "Report Review Ads": "report_review",
    "Completed Ads":     "completed",
    "Rejected Ads":      "rejected",
    "Closed Ads":        "closed",
}

# Badge colours per status — injected as a custom key on the model dict
# The template reads model_dict.badge_color
BADGE_COLOR = {
    "draft":         "#6b7280",  # gray
    "in_review":     "#f59e0b",  # amber  — needs attention
    "active":        "#10b981",  # green
    "qc_review":     "#6366f1",  # indigo
    "report_review": "#8b5cf6",  # purple
    "completed":     "#059669",  # dark green
    "rejected":      "#ef4444",  # red    — needs attention
    "closed":        "#9ca3af",  # light gray
}


def custom_get_app_list(self, request, app_label=None):
    app_list = AdminSite.get_app_list(self, request, app_label)

    ADS_MODEL_ORDER = {
        "DraftAd": 1,
        "InReviewAd": 2,
        "ActiveAd": 3,
        "QCReviewAd": 4,
        "ReportReviewAd": 5,
        "CompletedAd": 6,
        "RejectedAd": 7,
        "ClosedAd": 8,
        "AdSelection": 9,
    }

    status_counts = {
        row["status"]: row["total"]
        for row in Ad.objects.values("status").annotate(total=Count("id"))
    }

    object_name_to_status = {
        "DraftAd": "draft",
        "InReviewAd": "in_review",
        "ActiveAd": "active",
        "QCReviewAd": "qc_review",
        "ReportReviewAd": "report_review",
        "CompletedAd": "completed",
        "RejectedAd": "rejected",
        "ClosedAd": "closed",
    }

    for app in app_list:
        if app["app_label"] == "ads":
            app["models"].sort(
                key=lambda m: ADS_MODEL_ORDER.get(m["object_name"], 999)
            )

            for model_dict in app["models"]:
                object_name = model_dict["object_name"]
                original_name = model_dict["name"]

                if object_name == "AdSelection":
                    count = AdSelection.objects.count()
                else:
                    status_value = object_name_to_status.get(object_name)
                    count = status_counts.get(status_value, 0) if status_value else 0

                # hide badge when count is 0
                if count > 0:
                    model_dict["name"] = format_html(
                        '{} <span style="display:inline-flex;align-items:center;justify-content:center;min-width:22px;height:22px;padding:0 6px;margin-left:8px;border-radius:999px;background:#ef4444;color:white;font-size:12px;font-weight:600;line-height:1;">{}</span>',
                        original_name,
                        count,
                    )
                else:
                    model_dict["name"] = original_name

    return app_list

admin.site.get_app_list = MethodType(custom_get_app_list, admin.site)