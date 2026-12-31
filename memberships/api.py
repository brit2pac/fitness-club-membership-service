from collections.abc import Callable
from typing import Any

from django.contrib.auth import get_user_model
from django.db.models import QuerySet
from rest_framework import mixins, permissions, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.request import Request
from rest_framework.response import Response

from payments.models import Payment
from plans.api import PlanSerializer
from plans.models import MembershipPlan

from memberships import services
from memberships.models import Membership


class PaymentSerializer(serializers.ModelSerializer):
    class Meta:
        model = Payment
        fields = ["id", "status", "type", "session_url", "session_id", "money_to_pay"]


class MembershipSerializer(serializers.ModelSerializer):
    plan = PlanSerializer(read_only=True)
    payments = PaymentSerializer(many=True, read_only=True)

    class Meta:
        model = Membership
        fields = [
            "id",
            "member",
            "plan",
            "start_date",
            "end_date",
            "status",
            "auto_renew",
            "price_at_purchase",
            "frozen_from",
            "frozen_to",
            "payments",
        ]
        read_only_fields = fields


class PurchaseSerializer(serializers.Serializer):
    # Обычный пользователь может не указывать member_id: абонемент оформится на него.
    member_id = serializers.PrimaryKeyRelatedField(
        queryset=get_user_model().objects.all(), required=False
    )
    plan_id = serializers.PrimaryKeyRelatedField(queryset=MembershipPlan.objects.all())
    auto_renew = serializers.BooleanField(default=False)


class FreezeSerializer(serializers.Serializer):
    from_date = serializers.DateField()
    to_date = serializers.DateField()


class MembershipFilterSerializer(serializers.Serializer):
    """Проверка параметров фильтра списка, чтобы неверное значение давало 400, а не 500."""

    status = serializers.ChoiceField(choices=Membership.Status.choices, required=False)
    auto_renew = serializers.BooleanField(required=False)
    from_date = serializers.DateField(required=False)
    to_date = serializers.DateField(required=False)
    member_id = serializers.IntegerField(required=False)


# параметр запроса -> поле сериализатора -> условие в базе
LIST_FILTERS = [
    ("status", "status", "status"),
    ("auto_renew", "auto_renew", "auto_renew"),
    ("from", "from_date", "start_date__gte"),
    ("to", "to_date", "end_date__lte"),
]


class MembershipViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    viewsets.GenericViewSet,
):
    serializer_class = MembershipSerializer
    permission_classes = [permissions.IsAuthenticated]
    queryset = (
        Membership.objects.select_related("plan")
        .prefetch_related("payments")
        .order_by("id")
    )

    def get_queryset(self) -> QuerySet[Membership]:
        qs = super().get_queryset()
        if getattr(self, "swagger_fake_view", False):
            return qs.none()
        user = self.request.user
        # Обычный пользователь видит и меняет только свои абонементы.
        if not user.is_staff:
            qs = qs.filter(member=user)
        # Фильтры нужны только списку (freeze использует from/to для другого).
        if self.action != "list":
            return qs

        params = self.request.query_params
        filters = list(LIST_FILTERS)
        if user.is_staff:  # фильтр member_id доступен только администраторам
            filters.append(("member_id", "member_id", "member_id"))
        data = {field: params[param] for param, field, _ in filters if param in params}
        parsed = MembershipFilterSerializer(data=data)
        parsed.is_valid(raise_exception=True)
        for _, field, lookup in filters:
            if field in parsed.validated_data:
                qs = qs.filter(**{lookup: parsed.validated_data[field]})
        return qs

    def create(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        data = PurchaseSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        member = data.validated_data.get("member_id", request.user)
        if not request.user.is_staff and member != request.user:
            raise PermissionDenied("You can only buy a membership for yourself.")
        try:
            item = services.purchase(
                member,
                data.validated_data["plan_id"],
                data.validated_data["auto_renew"],
                request=request,
            )
        except services.BusinessError as exc:
            raise serializers.ValidationError(str(exc)) from exc
        return Response(self.get_serializer(item).data, status=status.HTTP_201_CREATED)

    def perform_action(
        self, fn: Callable[..., Membership], *args: Any, **kwargs: Any
    ) -> Response:
        try:
            item = fn(self.get_object(), *args, **kwargs)
        except services.BusinessError as exc:
            raise serializers.ValidationError(str(exc)) from exc
        return Response(self.get_serializer(item).data)

    @action(detail=True, methods=["post"])
    def freeze(self, request: Request, pk: str | None = None) -> Response:
        data = FreezeSerializer(
            data={
                "from_date": request.query_params.get("from"),
                "to_date": request.query_params.get("to"),
            }
        )
        data.is_valid(raise_exception=True)
        return self.perform_action(
            services.freeze,
            data.validated_data["from_date"],
            data.validated_data["to_date"],
        )

    @action(detail=True, methods=["post"])
    def resume(self, request: Request, pk: str | None = None) -> Response:
        return self.perform_action(services.resume)

    @action(detail=True, methods=["post"])
    def cancel(self, request: Request, pk: str | None = None) -> Response:
        return self.perform_action(services.cancel)

    @action(detail=True, methods=["post"])
    def upgrade(self, request: Request, pk: str | None = None) -> Response:
        data = serializers.PrimaryKeyRelatedField(queryset=MembershipPlan.objects.all())
        try:
            plan = data.run_validation(request.query_params.get("plan_id"))
        except serializers.ValidationError as exc:
            raise serializers.ValidationError({"plan_id": exc.detail}) from exc
        return self.perform_action(services.upgrade, plan, request=request)

    @action(detail=True, methods=["post"], permission_classes=[permissions.IsAdminUser])
    def extend(self, request: Request, pk: str | None = None) -> Response:
        """Ручное продление администратором: ``?days=N``."""
        field = serializers.IntegerField(
            min_value=1, max_value=services.MAX_EXTEND_DAYS
        )
        try:
            days = field.run_validation(request.query_params.get("days"))
        except serializers.ValidationError as exc:
            raise serializers.ValidationError({"days": exc.detail}) from exc
        return self.perform_action(services.extend, days)
