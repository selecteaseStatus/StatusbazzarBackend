
from django.urls import path 
from . import views

urlpatterns = [
    path('promotor_login_email/', views.promoter_login_email , name="promotor_login_email"),
    path('promoter/verify-otp/', views.verify_promoter_otp,  name='promoter_verify_otp'),
    path("api/send-otp/", views.send_whatsapp_otp, name="send_whatsapp_otp"),
    path("api/verify-otp/", views.verify_whatsapp_otp, name="verify_wa"),
    path('client/', views.client_profile, name='client-profile'),
    path('client/verify-otp/', views.client_signup_verify_otp, name='client-verify-otp'),
    path('auth/google/', views.google_login, name='google_login'),
    path('verfied/', views.verified, name='verified'),
]