from django.db import models
from authentication.models import Client , Promoter
from django.contrib.postgres.fields import ArrayField
import os
import uuid

def ad_upload_to(instance, filename):
    base, ext = os.path.splitext(filename)
    ext = ext.lower()
    client_part = f"client-{getattr(instance, 'client_id', 'unknown')}"
    return f"content/{client_part}/{uuid.uuid4().hex}{ext}"


class Ad(models.Model):
    AD_TYPE_CHOICES = [('video', 'Video'), ('photo', 'Photo')]
    DURATION_CHOICES = [(24, '24 hours'), (48, '48 hours')]
    PLATFORM_CHOICES = [
        ('whatsapp',  'WhatsApp Status'),
        ('instagram', 'Instagram Stories'),
        ('combo',     'WhatsApp + Instagram'),
    ]
    STATUS_CHOICES = [
        ('draft',          'Draft'),           # created, not paid
        ('in_review',      'In Review'),        # paid, team reviewing (max 3h)
        ('active',         'Active'),           # approved & running
        ('qc_review',      'QC Review'),        # campaign duration ended
        ('report_review',  'Report Review'),    # client reviewing report
        ('completed',      'Completed'),        # payment released to promoters
        ('rejected',       'Rejected'),         # team rejected
        ('closed',         'Closed'),           # client rejected report, or manually closed by team after QC review
    ]

    INDUSTRY_CHOICES = [
        ('auto', 'Automotive'),
        ('fnb', 'Food & Beverage'),
        ('fashion', 'Fashion & Apparel'),
        ('beauty', 'Beauty & Personal Care'),
        ('electronics', 'Consumer Electronics'),
        ('home', 'Home & Living'),
        ('real_estate', 'Real Estate'),
        ('education', 'Education / EdTech'),
        ('healthcare', 'Healthcare / HealthTech'),
        ('finance', 'Finance / FinTech'),
        ('travel', 'Travel & Hospitality'),
        ('media', 'Entertainment & Media'),
        ('sports', 'Sports & Fitness'),
        ('grocery', 'Grocery / Quick Commerce'),
        ('logistics', 'Logistics / Mobility'),
        ('saas', 'B2B SaaS / IT Services'),
        ('gov', 'Government / PSU'),
        ('ngo', 'NGO / CSR'),
        ('ecommerce', 'E-commerce / Marketplaces'),
        ('other', 'Other'),
    ]

    TARGET_CUSTOMER_CHOICES = [
        # age/lifecycle
        ('teen_13_17', 'Teens (13–17)'),
        ('youth_18_24', 'Youth (18–24)'),
        ('young_25_34', 'Young Adults (25–34)'),
        ('adult_35_44', 'Adults (35–44)'),
        ('mid_45_54', 'Mid-Age (45–54)'),
        ('senior_55p', 'Seniors (55+)'),

        # role/affinity
        ('students', 'Students'),
        ('parents', 'Parents'),
        ('professionals', 'Working Professionals'),
        ('business_owners', 'Business Owners / SMB'),

        # spending power
        ('budget', 'Budget-conscious'),
        ('mass', 'Mass-market'),
        ('premium', 'Premium / High Income'),

        # location / language
        ('metro_t1', 'Metro / Tier-1'),
        ('t2_t3', 'Tier-2 / Tier-3 Cities'),
        ('hindi', 'Hindi-speaking'),
        ('english', 'English-speaking'),
        ('regional', 'Regional Language Audience'),

        # interests
        ('fitness', 'Fitness Enthusiasts'),
        ('gamers', 'Gamers'),
        ('foodies', 'Foodies'),
        ('travelers', 'Travelers'),
        ('techies', 'Tech Enthusiasts'),
        ('fashionistas', 'Fashion & Beauty Seekers'),
    ]

    MODERATION_STATUS_CHOICES = [
        ('pending',            'Pending'),
        ('passed',             'Passed'),
        ('needs_human_review', 'Needs Human Review'),
        ('auto_rejected',      'Auto Rejected'),
    ]

    REFUND_STATUS_CHOICES = [
        ('not_applicable', 'Not Applicable'),
        ('pending',        'Pending'),
        ('processed',      'Processed'),
        ('failed',         'Failed'),
    ]

    ad_type = models.CharField(max_length=10, choices=AD_TYPE_CHOICES)
    client = models.ForeignKey(Client, on_delete=models.CASCADE)
    industries = ArrayField(
        base_field=models.CharField(max_length=32, choices=INDUSTRY_CHOICES),
        default=list, blank=True
    )
    target_customers = ArrayField(
        base_field=models.CharField(max_length=32, choices=TARGET_CUSTOMER_CHOICES),
        default=list, blank=True
    ) 
    duration = models.IntegerField(choices=DURATION_CHOICES)
    price = models.IntegerField()
    expected_reach = models.IntegerField(default=1000 , null=True , blank=True)
    need_editing = models.BooleanField(default=False)
    product_url = models.URLField(max_length=500, null=True, blank=True)
    file = models.FileField(upload_to=ad_upload_to , null=True , blank=True)
    payment_completed = models.BooleanField(default=False)
    verify_before_submit = models.BooleanField(default=False)
    status            = models.CharField(max_length=20, choices=STATUS_CHOICES, default='draft')
    platform = models.CharField(
        max_length=20,
        choices=PLATFORM_CHOICES,
        default='whatsapp'
    )
    nsfw_cleared       = models.BooleanField(default=False)
    auto_review_passed = models.BooleanField(default=False)
    moderation_status  = models.CharField(
        max_length=30,
        choices=MODERATION_STATUS_CHOICES,
        default='pending',
    )
    rejection_reason   = models.TextField(null=True, blank=True)
    paid_at            = models.DateTimeField(null=True, blank=True)
    refund_status = models.CharField(
    max_length=20,
    choices=REFUND_STATUS_CHOICES,
    default='not_applicable',
    )
    refund_amount = models.IntegerField(null=True, blank=True)
    refund_reason = models.TextField(null=True, blank=True)
    refunded_at = models.DateTimeField(null=True, blank=True)
    activated_at      = models.DateTimeField(null=True, blank=True)   # when it went active
    created_at        = models.DateTimeField(auto_now_add=True)
    updated_at        = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"Ad {self.id} | {self.client} | {self.status}"
    
class AdSelection(models.Model):
    promoter = models.ForeignKey(Promoter, on_delete=models.CASCADE)
    ad = models.ForeignKey(Ad, on_delete=models.CASCADE)
    client = models.ForeignKey(Client, on_delete=models.CASCADE)

class DraftAd(Ad):
    class Meta:
        proxy = True
        verbose_name = "Draft Ad"
        verbose_name_plural = "Draft Ads"


class InReviewAd(Ad):
    class Meta:
        proxy = True
        verbose_name = "Ad In Review"
        verbose_name_plural = "Ads In Review"


class ActiveAd(Ad):
    class Meta:
        proxy = True
        verbose_name = "Active Ad"
        verbose_name_plural = "Active Ads"


class QCReviewAd(Ad):
    class Meta:
        proxy = True
        verbose_name = "QC Review Ad"
        verbose_name_plural = "QC Review Ads"


class CompletedAd(Ad):
    class Meta:
        proxy = True
        verbose_name = "Completed Ad"
        verbose_name_plural = "Completed Ads"


class RejectedAd(Ad):
    class Meta:
        proxy = True
        verbose_name = "Rejected Ad"
        verbose_name_plural = "Rejected Ads"

class ReportReviewAd(Ad):
    class Meta:
        proxy = True
        verbose_name = "Report Review Ad"
        verbose_name_plural = "Report Review Ads"

class ClosedAd(Ad):
    class Meta:
        proxy = True
        verbose_name = "Closed Ad"
        verbose_name_plural = "Closed Ads"