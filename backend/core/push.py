"""
Push-уведомления на телефон (Web Push, стандарт браузеров; работает и в установленном PWA).

Ключи сервера (VAPID) берутся из переменных окружения VAPID_PUBLIC_KEY / VAPID_PRIVATE_KEY.
Нет ключей — push просто выключен, остальное приложение работает как обычно.
Отправка идёт в фоне после сохранения в базу: запрос пользователя не ждёт ответа Google/Apple.
"""
import base64
import json
import logging
import threading

from django.conf import settings
from django.db import transaction
from django.utils import timezone

log = logging.getLogger(__name__)


def b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b'=').decode()


def generate_vapid_keys() -> dict:
    """Пара ключей сервера: приватный (32 байта) и публичный (точка P-256) в base64url."""
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    key = ec.generate_private_key(ec.SECP256R1())
    private = key.private_numbers().private_value.to_bytes(32, 'big')
    public = key.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    return {'public': b64url(public), 'private': b64url(private)}


def enabled() -> bool:
    return bool(getattr(settings, 'VAPID_PUBLIC_KEY', '') and getattr(settings, 'VAPID_PRIVATE_KEY', ''))


def _send_now(subscription_ids, payload: str):
    from pywebpush import WebPushException, webpush
    from .models import PushSubscription
    for sub in PushSubscription.objects.filter(id__in=subscription_ids):
        try:
            webpush(
                subscription_info={'endpoint': sub.endpoint, 'keys': {'p256dh': sub.p256dh, 'auth': sub.auth}},
                data=payload,
                vapid_private_key=settings.VAPID_PRIVATE_KEY,
                vapid_claims={'sub': settings.VAPID_SUBJECT},
                ttl=24 * 3600,
                timeout=10,
            )
            PushSubscription.objects.filter(pk=sub.pk).update(last_success_at=timezone.now())
        except WebPushException as e:
            status = getattr(e.response, 'status_code', None)
            if status in (404, 410):  # приложение удалено или разрешение отозвано — подписка мертва
                sub.delete()
            else:
                log.warning('push не отправлен (%s): %s', status, e)
        except Exception:  # сеть и т.п. — не ломаем приложение из-за уведомления
            log.exception('push не отправлен')


def send_to_user(user, title: str, body: str, url: str = '/#/tasks', tag: str = ''):
    """Отправить push на все устройства пользователя (в фоне, после коммита транзакции)."""
    if not enabled() or user is None:
        return
    from .models import PushSubscription
    ids = list(PushSubscription.objects.filter(user=user).values_list('id', flat=True))
    if not ids:
        return
    payload = json.dumps({'title': title, 'body': body, 'url': url, 'tag': tag}, ensure_ascii=False)

    def start():
        if getattr(settings, 'PUSH_SYNC', False):  # в тестах и командах — сразу, без потока
            _send_now(ids, payload)
        else:
            threading.Thread(target=_send_now, args=(ids, payload), daemon=True).start()
    transaction.on_commit(start)
