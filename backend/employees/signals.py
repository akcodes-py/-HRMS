from django.contrib.auth import get_user_model
from django.db.models.signals import post_save
from django.dispatch import receiver

from .models import Employee

User = get_user_model()


@receiver(post_save, sender=User)
def create_employee_profile(sender, instance, created, **kwargs):
    """Every non-admin account gets an employee profile automatically."""
    if not created:
        return
    if instance.role == User.Role.ADMIN or instance.is_superuser:
        return
    Employee.objects.get_or_create(user=instance)
