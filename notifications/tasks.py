from celery import shared_task

from .services import send_message


@shared_task
def notify(message):
    return send_message(message)
