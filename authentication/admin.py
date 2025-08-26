from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from .models import User, Client, QCUser, Promoter


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    model = User
    list_display = ("email", "verified", "is_client", "is_qc_user", "is_promoter", "is_staff", "is_active")
    list_filter = ("is_client", "is_qc_user", "is_promoter", "is_staff", "is_active", "verified")
    ordering = ("email",)
    search_fields = ("email",)
    list_select_related = ()

    # 👇 Mark non-editable fields as read-only
    readonly_fields = ("last_login", "date_joined")

    fieldsets = (
        (None, {"fields": ("email", "password")}),
        ("Permissions", {"fields": ("is_active", "is_staff", "is_superuser", "groups", "user_permissions")}),
        ("Roles", {"fields": ("is_client", "is_qc_user", "is_promoter", "verified")}),
        ("Important dates", {"fields": ("last_login", "date_joined")}),
    )

    add_fieldsets = (
        (None, {
            "classes": ("wide",),
            "fields": (
                "email", "password1", "password2",
                "is_client", "is_qc_user", "is_promoter", "verified",
                "is_staff", "is_active"
            ),
        }),
    )

    filter_horizontal = ("groups", "user_permissions")


@admin.register(Client)
class ClientAdmin(admin.ModelAdmin):
    list_display = ("user", "business", "business_size", "phone_number", "whatsapp")
    search_fields = ("business", "phone_number", "user__email")
    list_filter = ("business_size", "whatsapp")


@admin.register(QCUser)
class QCUserAdmin(admin.ModelAdmin):
    list_display = ("user", "emp_id")
    search_fields = ("emp_id", "user__email")


@admin.register(Promoter)
class PromoterAdmin(admin.ModelAdmin):
    list_display = ("user", "profession", "contact_count", "total_earning", "balance", "no_of_ads", "whatsapp_number")
    search_fields = ("profession", "whatsapp_number", "user__email")
    list_filter = ("profession",)
