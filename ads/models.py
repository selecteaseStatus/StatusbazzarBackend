from django.db import models
from authentication.models import Client , Promoter
from django.contrib.postgres.fields import ArrayField
class Ad(models.Model):
    AD_TYPE_CHOICES = [('video', 'Video'), ('photo', 'Photo')]
    DURATION_CHOICES = [(24, '24 hours'), (48, '48 hours')]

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
    file = models.FileField(upload_to='ads/')
    verify_before_submit = models.BooleanField(default=False)

class AdSelection(models.Model):
    promoter = models.ForeignKey(Promoter, on_delete=models.CASCADE)
    ad = models.ForeignKey(Ad, on_delete=models.CASCADE)
    client = models.ForeignKey(Client, on_delete=models.CASCADE)