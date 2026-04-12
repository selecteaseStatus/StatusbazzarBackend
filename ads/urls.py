from django.urls import path
from . import views

urlpatterns = [
    path("", views.create_ad, name="ad-create"),
    path("pricing/", views.get_pricing, name="ad-pricing"),
]