"""
Краткая схема API для ИИ (/api/schema/ai/): только то, что нужно, чтобы ставить задачи
сотрудникам и вести клиентов. Адреса те же, что у полного API.
"""
from django.urls import include, path
from drf_spectacular.utils import extend_schema, extend_schema_view
from rest_framework.routers import DefaultRouter

from core.views import ClientViewSet, PlanViewSet, ProjectViewSet, SubTaskViewSet, TaskViewSet, UserViewSet


class ReadOnlyUsers(UserViewSet):
    """Сотрудники — только просмотр: чтобы ИИ знал, кому ставить задачу (id, имя, роли)."""
    http_method_names = ['get', 'head', 'options']


hide = extend_schema(exclude=True)


@extend_schema_view(due_monthly=hide, my=hide)
class ReadOnlyProjects(ProjectViewSet):
    """Проекты — только просмотр: чтобы привязать задачу к проекту."""
    http_method_names = ['get', 'head', 'options']


@extend_schema_view(choices=hide)
class AiClients(ClientViewSet):
    pass


@extend_schema_view(team=hide, stats=hide)
class AiPlan(PlanViewSet):
    pass


router = DefaultRouter()
router.register('tasks', TaskViewSet, basename='tasks')
router.register('subtasks', SubTaskViewSet, basename='subtasks')
router.register('clients', AiClients, basename='clients')
router.register('users', ReadOnlyUsers, basename='users')
router.register('projects', ReadOnlyProjects, basename='projects')
router.register('plan', AiPlan, basename='plan')

urlpatterns = [path('api/', include(router.urls))]
