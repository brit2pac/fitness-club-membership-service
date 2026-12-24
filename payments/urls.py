from django.urls import path

from .views import cancel, success

urlpatterns = [
    path("success/", success, name="payment-success"),
    path("cancel/", cancel, name="payment-cancel"),
]
