from decimal import Decimal
from typing import Any

from django.db.models import QuerySet
from django.db.models.deletion import ProtectedError
from rest_framework import serializers, status, viewsets
from rest_framework.request import Request
from rest_framework.response import Response

from plans.models import MembershipPlan
from users.permissions import IsAdminOrReadOnly


class PlanSerializer(serializers.ModelSerializer):
    class Meta:
        model = MembershipPlan
        fields = ["id", "name", "code", "duration_days", "price", "tier"]

    def validate_duration_days(self, value: int) -> int:
        if value <= 0:
            raise serializers.ValidationError("Duration must be positive.")
        return value

    def validate_price(self, value: Decimal) -> Decimal:
        if value <= 0:
            raise serializers.ValidationError("Price must be positive.")
        return value


class PlanViewSet(viewsets.ModelViewSet):
    serializer_class = PlanSerializer
    permission_classes = [IsAdminOrReadOnly]
    queryset = MembershipPlan.objects.all().order_by("id")

    def get_queryset(self) -> QuerySet[MembershipPlan]:
        queryset = super().get_queryset()
        tier = self.request.query_params.get("tier")
        return queryset.filter(tier=tier) if tier else queryset

    def destroy(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        instance = self.get_object()
        try:
            self.perform_destroy(instance)
        except ProtectedError:
            return Response(
                {"detail": "This plan has memberships and cannot be deleted."},
                status=status.HTTP_409_CONFLICT,
            )
        return Response(status=status.HTTP_204_NO_CONTENT)
