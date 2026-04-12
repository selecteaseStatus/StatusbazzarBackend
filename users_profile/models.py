from django.db import models
from django.core.exceptions import ValidationError
from authentication.models import Client , Promoter
from django.conf import settings

CITY_CHOICES = [
    ('pune',          'Pune'),
    ('mumbai',        'Mumbai'),
    ('aheliyannagar', 'Aheliyanagar'),
    ('udaipur',       'Udaipur'),
    ('jaipur',        'Jaipur'),
]

# 2. Define whether this profile covers all of India or just one city
LOCATION_SCOPE_CHOICES = [
    ('pan_india',     'Pan India'),
    ('specific_city', 'Specific City'),
]

class ClientProfile(models.Model):
    client         = models.OneToOneField(Client, on_delete=models.CASCADE, related_name='profile')
    location_scope = models.CharField(
        max_length=13,
        choices=LOCATION_SCOPE_CHOICES,
        default='pan_india',
        help_text="Whether the client needs coverage Pan India or in a specific city"
    )
    city           = models.CharField(
        max_length=20,
        choices=CITY_CHOICES,
        blank=True,
        null=True,
        help_text="Select a city (only required if scope is ‘Specific City’)"
    )

    def clean(self):
        if self.location_scope == 'specific_city' and not self.city:
            raise ValidationError({'city': "Please select a city if scope is 'Specific City'."})

    def __str__(self):
        if self.location_scope == 'pan_india':
            return f"{self.client.user.email} – Pan India"
        return f"{self.client.user.email} – {self.get_city_display()}"

class PromoterProfile(models.Model):
    promoter       = models.OneToOneField(Promoter, on_delete=models.CASCADE, related_name='profile')
    location_scope = models.CharField(
        max_length=13,
        choices=LOCATION_SCOPE_CHOICES,
        default='pan_india',
        help_text="Pan India or Specific City"
    )
    city           = models.CharField(
        max_length=20,
        choices=CITY_CHOICES,
        blank=True, null=True,
        help_text="Optional: only if scope is Specific City"
    )
    profile_picture = models.ImageField(upload_to='promoter_pics/', blank=True, null=True)
    
    def clean(self):
        if self.location_scope == 'specific_city' and not self.city:
            raise ValidationError({'city': "Select a city if you chose 'Specific City'."})

    def __str__(self):
        if self.location_scope == 'pan_india':
            return f"{self.promoter.user.email} – Pan India"
        return f"{self.promoter.user.email} – {self.get_city_display()}"
