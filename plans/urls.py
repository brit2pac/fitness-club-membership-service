from rest_framework.routers import DefaultRouter

from plans.api import PlanViewSet

router = DefaultRouter()
router.register("", PlanViewSet, basename="plan")
urlpatterns = router.urls
