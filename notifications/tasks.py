from celery import shared_task

from notifications.services import send_message


@shared_task
def notify(message: str) -> bool:
    return send_message(message)
