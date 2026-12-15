"""
Напоминания по расписанию (systemd-таймер раз в час): дедлайны задач, контакты с клиентами,
сроки серверов и оплат. Создаёт уведомления в колокольчике и отправляет push о задачах —
без этого они появлялись бы, только когда кто-то откроет приложение.
"""
from django.core.management.base import BaseCommand

from core.models import User
from core.services import generate_crm_notifications, generate_notifications, generate_task_notifications


class Command(BaseCommand):
    help = 'Сгенерировать напоминания и отправить push-уведомления'

    def handle(self, *args, **opts):
        from django.conf import settings
        settings.PUSH_SYNC = True  # в команде отправляем сразу, без фоновых потоков
        generate_notifications()
        users = User.objects.filter(is_active=True)
        for user in users:
            generate_task_notifications(user)
            generate_crm_notifications(user)
        self.stdout.write(f'Напоминания проверены для {users.count()} пользователей')
