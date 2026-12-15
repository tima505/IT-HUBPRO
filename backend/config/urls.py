from django.contrib import admin
from django.urls import include, path
from rest_framework.routers import DefaultRouter
from rest_framework_simplejwt.views import TokenRefreshView

from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

from core.views import (
    PushView, push_test,
    ApiKeyViewSet, ClientViewSet,
    PublicSiteView, PublicTaskView, DebtsView, ExpenseViewSet, FinanceView, HistoryView, MyTokenObtainPairView, NotificationViewSet, PlanViewSet, ProjectViewSet,
    ServerViewSet, SettingsView, SubTaskViewSet, TaskViewSet, UserViewSet, WorkerDashboardView, me,
)

router = DefaultRouter()
router.register('users', UserViewSet, basename='users')
router.register('projects', ProjectViewSet, basename='projects')
router.register('servers', ServerViewSet, basename='servers')
router.register('notifications', NotificationViewSet, basename='notifications')
router.register('tasks', TaskViewSet, basename='tasks')
router.register('subtasks', SubTaskViewSet, basename='subtasks')
router.register('plan', PlanViewSet, basename='plan')
router.register('expenses', ExpenseViewSet, basename='expenses')
router.register('clients', ClientViewSet, basename='clients')
router.register('api-keys', ApiKeyViewSet, basename='api-keys')

urlpatterns = [
    path('admin/', admin.site.urls),
    path('api/auth/login/', MyTokenObtainPairView.as_view()),
    path('api/auth/refresh/', TokenRefreshView.as_view()),
    path('api/auth/me/', me),
    path('api/push/', PushView.as_view()),
    path('api/push/test/', push_test),
    path('api/finance/', FinanceView.as_view()),
    path('api/debts/', DebtsView.as_view()),
    path('api/history/', HistoryView.as_view()),
    path('api/settings/', SettingsView.as_view()),
    path('api/worker/dashboard/', WorkerDashboardView.as_view()),
    # публичный сайт — без входа
    path('api/public/site/', PublicSiteView.as_view()),
    path('api/public/tasks/', PublicTaskView.as_view()),
    # описание API для ИИ и интеграций (открыто: в нём нет данных, только список действий)
    path('api/schema/', SpectacularAPIView.as_view(), name='schema'),
    path('api/schema/ai/', SpectacularAPIView.as_view(urlconf='config.ai_urls'), name='schema-ai'),
    path('api/docs/', SpectacularSwaggerView.as_view(url_name='schema'), name='docs'),
    path('api/', include(router.urls)),
]
