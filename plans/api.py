from rest_framework import serializers, viewsets

from users.permissions import IsAdminOrReadOnly

from .models import MembershipPlan


class PlanSerializer(serializers.ModelSerializer):
    class Meta:
        model = MembershipPlan
        fields = ["id", "name", "code", "duration_days", "price", "tier"]

    def validate_duration_days(self, value):
        if value <= 0:
            raise serializers.ValidationError("Duration must be positive.")
        return value

    def validate_price(self, value):
        if value <= 0:
            raise serializers.ValidationError("Price must be positive.")
        return value


class PlanViewSet(viewsets.ModelViewSet):
    serializer_class = PlanSerializer
    permission_classes = [IsAdminOrReadOnly]
    queryset = MembershipPlan.objects.all().order_by("id")

    def get_queryset(self):
        queryset = super().get_queryset()
        tier = self.request.query_params.get("tier")
        return queryset.filter(tier=tier) if tier else queryset
