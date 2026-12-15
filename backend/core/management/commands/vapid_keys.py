"""Сгенерировать ключи сервера для push-уведомлений (печатает строки для .env)."""
from django.core.management.base import BaseCommand

from core.push import generate_vapid_keys


class Command(BaseCommand):
    help = 'Сгенерировать VAPID-ключи для push-уведомлений'

    def handle(self, *args, **opts):
        keys = generate_vapid_keys()
        self.stdout.write(f"VAPID_PUBLIC_KEY={keys['public']}")
        self.stdout.write(f"VAPID_PRIVATE_KEY={keys['private']}")
