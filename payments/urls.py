from django.urls import path

from payments.views import cancel, success

urlpatterns = [
    path("success/", success, name="payment-success"),
    path("cancel/", cancel, name="payment-cancel"),
]
