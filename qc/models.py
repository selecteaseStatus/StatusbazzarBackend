from django.db import models
from ads.models import Ad
from authentication.models import Client, Promoter

class QCRecord(models.Model):
    STATUS_BEFORE_CHOICES = [
        ('approved', 'Approved'),
        ('rejected', 'Rejected'),
        ('rejected_overtime', 'Rejected Overtime'),
        ('submitted', 'Submitted')
    ]
    STATUS_AFTER_CHOICES = [
        ('submit_approved', 'Submit Approved'),
        ('submit_rejected', 'Submit Rejected'),
        ('submit_overtime', 'Submit Overtime')
    ]
    STATUS_CLIENT_SUBMIT = [
        ('client_approved', 'Client Approved'),
        ('client_reject', 'Client Reject'),
        ('paid', 'Paid')
    ]

    status_before = models.CharField(max_length=20, choices=STATUS_BEFORE_CHOICES)
    status_after = models.CharField(max_length=20, choices=STATUS_AFTER_CHOICES)
    status_client_submit = models.CharField(max_length=20, choices=STATUS_CLIENT_SUBMIT)
    ad = models.ForeignKey(Ad, on_delete=models.CASCADE)
    client = models.ForeignKey(Client, on_delete=models.CASCADE)
    promoter = models.ForeignKey(Promoter, on_delete=models.CASCADE)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"QCRecord {self.id} - Ad {self.ad.id}"


class QCRemark(models.Model):
    qc_record = models.ForeignKey(QCRecord, related_name='remarks', on_delete=models.CASCADE)
    text = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Remark for QC {self.qc_record.id}"
