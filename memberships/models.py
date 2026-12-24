from django.conf import settings
from django.db import models

from plans.models import MembershipPlan


class Membership(models.Model):
    class Status(models.TextChoices):
        ACTIVE = "ACTIVE"
        EXPIRED = "EXPIRED"
        FROZEN = "FROZEN"

    member = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    plan = models.ForeignKey(MembershipPlan, on_delete=models.PROTECT)
    start_date = models.DateField()
    end_date = models.DateField()
    status = models.CharField(max_length=10, choices=Status.choices)
    auto_renew = models.BooleanField(default=False)
    price_at_purchase = models.DecimalField(max_digits=10, decimal_places=2)
    frozen_from = models.DateField(null=True, blank=True)
    frozen_to = models.DateField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["member"],
                condition=models.Q(status__in=["ACTIVE", "FROZEN"]),
                name="one_open_membership",
            ),
            models.CheckConstraint(
                condition=models.Q(end_date__gte=models.F("start_date")),
                name="membership_date_order",
            ),
        ]
