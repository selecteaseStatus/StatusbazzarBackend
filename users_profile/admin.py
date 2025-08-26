# profiles/admin.py
from django.contrib import admin
from django.utils.html import format_html

from .models import ClientProfile, PromoterProfile


@admin.register(ClientProfile)
class ClientProfileAdmin(admin.ModelAdmin):
    list_display = (
        "client_email",
        "location_scope",
        "city_display",
    )
    list_filter = ("location_scope", "city")
    search_fields = ("client__user__email", "client__business")
    autocomplete_fields = ("client",)

    def get_queryset(self, request):
        qs = super().get_queryset(request)
        return qs.select_related("client__user")

    def client_email(self, obj):
        return obj.client.user.email
    client_email.short_description = "Client Email"

    def city_display(self, obj):
        if obj.location_scope == "pan_india":
            return "—"
        return obj.get_city_display()
    city_display.short_description = "City"


@admin.register(PromoterProfile)
class PromoterProfileAdmin(admin.ModelAdmin):
    list_display = (
        "promoter_email",
        "location_scope",
        "city_display",
        "photo_thumb",
    )
    list_filter = ("location_scope", "city")
    search_fields = ("promoter__user__email", "promoter__profession", "promoter__whatsapp_number")
    autocomplete_fields = ("promoter",)

    def get_queryset(self, request):
        qs = super().get_queryset(request)
        return qs.select_related("promoter__user")

    def promoter_email(self, obj):
        return obj.promoter.user.email
    promoter_email.short_description = "Promoter Email"

    def city_display(self, obj):
        if obj.location_scope == "pan_india":
            return "—"
        return obj.get_city_display()
    city_display.short_description = "City"

    def photo_thumb(self, obj):
        if obj.profile_picture:
            return format_html(
                '<img src="{}" style="height:40px;width:40px;object-fit:cover;border-radius:6px;" />',
                obj.profile_picture.url,
            )
        return "—"
    photo_thumb.short_description = "Photo"
