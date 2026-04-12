from django.urls import path
from . import views

urlpatterns = [
    path("client/profile/status/", views.client_profile_status, name="client-profile-status"),
    path("client/profile/",        views.client_profile_view,   name="client-profile"),
]