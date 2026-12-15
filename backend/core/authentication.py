"""
Вход по API-ключу — для ИИ-ассистентов и интеграций.

Ключ передаётся в заголовке:
    Authorization: Bearer ihp_xxxxxxxx…      (так подключают ChatGPT Actions и большинство ИИ)
или
    X-API-Key: ihp_xxxxxxxx…

Запрос выполняется от имени пользователя, создавшего ключ, и с его ролями.
Ключ «только чтение» разрешает лишь GET/HEAD/OPTIONS.
Обычные JWT-токены сотрудников этот класс не трогает — их проверяет следующий в списке.
"""
from django.utils import timezone
from rest_framework import authentication, exceptions

from .models import ApiKey

SAFE_METHODS = ('GET', 'HEAD', 'OPTIONS')


class ApiKeyAuthentication(authentication.BaseAuthentication):
    keyword = 'Bearer'

    def _raw_key(self, request):
        header = request.META.get('HTTP_X_API_KEY', '').strip()
        if header:
            return header
        auth = authentication.get_authorization_header(request).decode('latin-1').split()
        if len(auth) == 2 and auth[0] in ('Bearer', 'Api-Key') and auth[1].startswith(ApiKey.PREFIX):
            return auth[1]
        return None

    def authenticate(self, request):
        raw = self._raw_key(request)
        if not raw:
            return None  # не наш формат — пусть проверит JWT
        key = (ApiKey.objects.select_related('user')
               .filter(key_hash=ApiKey.hash(raw), revoked_at__isnull=True).first())
        if key is None or not key.user.is_active:
            raise exceptions.AuthenticationFailed('Неверный или отозванный API-ключ.')
        if key.read_only and request.method not in SAFE_METHODS:
            raise exceptions.PermissionDenied('Этот API-ключ только для чтения.')
        # отметка использования — не чаще раза в минуту, чтобы не писать в базу на каждый запрос
        now = timezone.now()
        if not key.last_used_at or (now - key.last_used_at).total_seconds() > 60:
            ApiKey.objects.filter(pk=key.pk).update(last_used_at=now)
        return key.user, key

    def authenticate_header(self, request):
        return self.keyword


# описание схемы авторизации для OpenAPI (/api/schema/)
try:
    from drf_spectacular.extensions import OpenApiAuthenticationExtension

    class ApiKeyAuthenticationScheme(OpenApiAuthenticationExtension):
        target_class = 'core.authentication.ApiKeyAuthentication'
        name = 'ApiKey'

        def get_security_definition(self, auto_schema):
            return {'type': 'http', 'scheme': 'bearer', 'bearerFormat': 'ihp_…',
                    'description': 'API-ключ из «Настройки → API-ключи для ИИ»: Authorization: Bearer ihp_…'}
except ImportError:  # библиотека описания API не установлена — вход по ключу всё равно работает
    pass
