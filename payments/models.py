from django.db import models


class Payment(models.Model):
    class Status(models.TextChoices):
        PENDING = "PENDING"
        PAID = "PAID"

    class Type(models.TextChoices):
        MEMBERSHIP_PURCHASE = "MEMBERSHIP_PURCHASE"
        UPGRADE_FEE = "UPGRADE_FEE"

    membership = models.ForeignKey(
        "memberships.Membership", on_delete=models.PROTECT, related_name="payments"
    )
    status = models.CharField(
        max_length=10, choices=Status.choices, default=Status.PENDING
    )
    type = models.CharField(max_length=20, choices=Type.choices)
    session_url = models.URLField(max_length=1000, blank=True)
    session_id = models.CharField(max_length=255, blank=True, db_index=True)
    money_to_pay = models.DecimalField(max_digits=10, decimal_places=2)
