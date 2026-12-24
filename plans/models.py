from django.db import models


class MembershipPlan(models.Model):
    class Tier(models.TextChoices):
        BASIC = "BASIC"
        STANDARD = "STANDARD"
        PREMIUM = "PREMIUM"

    name = models.CharField(max_length=120)
    code = models.SlugField(unique=True)
    duration_days = models.PositiveIntegerField()
    price = models.DecimalField(max_digits=10, decimal_places=2)
    tier = models.CharField(max_length=10, choices=Tier.choices)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(duration_days__gt=0), name="plan_positive_duration"
            ),
            models.CheckConstraint(
                condition=models.Q(price__gt=0), name="plan_positive_price"
            ),
        ]
