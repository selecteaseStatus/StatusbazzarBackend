from django.db import models
from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin

class UserManager(BaseUserManager):
    def create_user(self, email, password=None, **extra_fields):
        if not email:
            raise ValueError("Users must have an email address")
        email = self.normalize_email(email)
        user = self.model(email=email, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields.setdefault('is_staff', True)
        extra_fields.setdefault('is_superuser', True)
        return self.create_user(email, password, **extra_fields)

class User(AbstractBaseUser, PermissionsMixin):
    email = models.EmailField(unique=True)
    verified = models.BooleanField(default=False)
    is_client = models.BooleanField(default=False)
    is_qc_user = models.BooleanField(default=False)
    is_promoter = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False)
    date_joined = models.DateTimeField(auto_now_add=True)

    objects = UserManager()

    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = []

    def __str__(self):
        return self.email


class Client(models.Model):
    BUSINESS_SIZE_CHOICES = [
        ('pre_seed',    'Pre‑Seed Startup'),
        ('seed',        'Seed Stage Startup'),
        ('series_a',    'Series A Stage'),
        ('series_b',    'Series B Stage'),
        ('series_c',    'Series C Stage'),
        ('growth',      'Growth Stage Company'),
        ('mature',      'Mature Business'),
        ('enterprise',  'Enterprise'),
    ]
    user = models.OneToOneField(User, on_delete=models.CASCADE)
    business = models.CharField(max_length=255 )
    business_size = models.CharField(
        max_length=20,
        choices=BUSINESS_SIZE_CHOICES,
        default='pre_seed',
        help_text='Select the current funding/stage of the business'
    )
    phone_number = models.CharField(max_length=20)
    whatsapp = models.BooleanField(default=False)

class QCUser(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE)
    emp_id = models.CharField(max_length=50)

class Promoter(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE)
    profession = models.CharField(max_length=100, blank=True , null=True)
    contact_count = models.IntegerField(blank=True , null=True)
    total_earning = models.DecimalField(max_digits=10, decimal_places=2 , blank=True, null=True)
    balance = models.DecimalField(max_digits=10, decimal_places=2 , blank=True, null=True)
    no_of_ads = models.IntegerField(blank=True, null=True)
    whatsapp_number = models.CharField(max_length=20 , blank=True, null=True)
    
