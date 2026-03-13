from .models import Notification


def create_notification(recipient, title, message, category=Notification.CategoryChoices.INFO, link=''):
    """
        hu: Kiszolgáló függvény értesítések létrehozásához.
        en: Helper function for creating notifications.
    """
    return Notification.objects.create(
        recipient=recipient,
        title=title,
        message=message,
        category=category,
        link=link
    )
