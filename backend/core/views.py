from datetime import date as Date, timedelta

from django.conf import settings
from django.db import transaction
from django.db.models import ProtectedError, Q
from django.utils import timezone
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action, api_view, permission_classes
from rest_framework.permissions import AllowAny, BasePermission, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.views import TokenObtainPairView

from .exceptions import validate_or_raise
from .models import (
    PushSubscription,
    ApiKey, Client, ClientActivity, ClientStatus,
    Bucket, Expense, ExpenseCategory, GlobalSettings, Notification, Payment,
    PaymentKind, PlanItem,
    PlanPeriod, Project,
    ProjectComment, ProjectStatus, ReviewStatus, Server, ServerRenewal,
    ServerStatus, SubTask, Task, TaskStatus, User, WorkerPayout, term_end, week_start,
)
from .serializers import (
    ApiKeySerializer, ClientActivitySerializer, ClientDetailSerializer, ClientSerializer, record_status_change,
    AddPaymentSerializer, CarryOverSerializer, PublicProjectSerializer, PublicTaskListSerializer, PublicTaskSerializer,
    PublicWorkerSerializer, public_projects, public_workers, ExpenseSerializer, FinishSerializer, PlanItemSerializer, GlobalSettingsSerializer, MonthlyPaymentSerializer,
    MyTokenObtainPairSerializer, NotificationSerializer, ProfileSerializer, ProjectCreateSerializer,
    ProjectSerializer, RenewSerializer, ServerSerializer, SubTaskSerializer, TaskSerializer,
    UserManageSerializer, UserSerializer, WorkerPayoutCreateSerializer, WorkerProjectSerializer,
    project_serializer_for, serialize_projects,
)
from .services import (
    _admins, _testers, activity_log, debts_summary, expense_report, finance_breakdown, finance_summary, fund_balances,
    generate_crm_notifications, generate_notifications, generate_task_notifications, notify_client_task, notify_review, notify_task_assigned,
    notify_task_changed, notify_task_deleted, describe_task_changes, task_snapshot,
    plan_stats, refresh_server_statuses, task_report, team_plans, worker_earnings,
)


def bad_request(detail):
    return Response({'detail': detail}, status=status.HTTP_400_BAD_REQUEST)


class IsAdmin(BasePermission):
    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and request.user.is_admin)


class MyTokenObtainPairView(TokenObtainPairView):
    serializer_class = MyTokenObtainPairSerializer


@api_view(['GET', 'PATCH'])
@permission_classes([IsAuthenticated])
def me(request):
    """Свой профиль: посмотреть и изменить имя, телефон, пароль."""
    if request.method == 'PATCH':
        serializer = ProfileSerializer(request.user, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
    return Response(UserSerializer(request.user).data)


# --------------------------------------------------------------------------- #
#  Пользователи: админы, рабочие, тестировщики
# --------------------------------------------------------------------------- #
class UserViewSet(viewsets.ModelViewSet):
    serializer_class = UserManageSerializer
    permission_classes = [IsAdmin]

    def get_queryset(self):
        qs = User.objects.order_by('full_name', 'username')
        role = self.request.query_params.get('role')
        if role in User.ROLE_FIELDS:
            qs = qs.filter(**{User.ROLE_FIELDS[role]: True})
        return qs

    def destroy(self, request, *args, **kwargs):
        user = self.get_object()
        if user.id == request.user.id:
            return bad_request('Нельзя удалить самого себя.')
        try:
            user.delete()
        except ProtectedError:
            return bad_request('За этим рабочим закреплены проекты — удалить его нельзя.')
        return Response(status=status.HTTP_204_NO_CONTENT)


# --------------------------------------------------------------------------- #
#  Проекты
# --------------------------------------------------------------------------- #
# новые платежи: оплата за проект (сколько угодно частями) или ежемесячная
NEW_PAYMENT_KINDS = [PaymentKind.PAYMENT, PaymentKind.MONTHLY]


class ProjectViewSet(viewsets.ModelViewSet):
    def get_permissions(self):
        if self.action in ['list', 'retrieve', 'my', 'finish', 'submit', 'review', 'comment']:
            return [IsAuthenticated()]
        return [IsAdmin()]

    def get_serializer_class(self):
        if self.action == 'create':
            return ProjectCreateSerializer
        return ProjectSerializer  # для правок (только админ); чтение — через serialize_projects

    def list(self, request, *args, **kwargs):
        return Response(serialize_projects(request.user, self.get_queryset()))

    def retrieve(self, request, *args, **kwargs):
        project = self.get_object()
        return Response(project_serializer_for(request.user, project)(project).data)

    def get_queryset(self):
        qs = Project.objects.select_related('worker', 'reviewer').prefetch_related(
            'payments', 'payouts__worker', 'servers__renewals', 'servers__project', 'comments__author')
        user = self.request.user
        if not user.is_authenticated or user.is_admin:
            return qs
        # роли совмещаются: свои проекты (рабочий) + все неотменённые (тестировщик)
        own = Q(worker=user) if user.is_worker else Q(pk__in=[])
        if user.is_tester:
            return qs.filter(own | ~Q(status=ProjectStatus.CANCELLED))
        return qs.filter(own)

    def _respond(self, project, code=status.HTTP_200_OK):
        """Свежий проект в том виде, в каком его видит текущий пользователь."""
        project = self.get_queryset().get(pk=project.pk)
        return Response(project_serializer_for(self.request.user, project)(project).data, status=code)

    @action(detail=False, methods=['get'])
    def my(self, request):
        qs = self.get_queryset().filter(worker=request.user)
        return Response(WorkerProjectSerializer(qs, many=True).data)

    # ----- проверка тестировщиком ------------------------------------------ #
    @action(detail=True, methods=['post'])
    def submit(self, request, pk=None):
        """Рабочий отправляет проект на проверку и пишет, что сделано."""
        project = self.get_object()
        user = request.user
        if not user.is_admin and project.worker_id != user.id:
            return Response({'detail': 'Отправить на проверку может только рабочий проекта.'},
                            status=status.HTTP_403_FORBIDDEN)
        if project.status != ProjectStatus.ACTIVE:
            return bad_request('Проект не в работе.')
        if project.review_status == ReviewStatus.REVIEW:
            return bad_request('Проект уже на проверке.')
        if project.review_status == ReviewStatus.ACCEPTED:
            return bad_request('Проект уже принят тестировщиком.')
        text = (request.data.get('text') or '').strip()
        if not text:
            return bad_request('Напишите, что сделано, — это увидит тестировщик.')

        project.review_status = ReviewStatus.REVIEW
        project.finished_date = timezone.localdate()  # сдача считается с момента отправки
        project.save()
        comment = ProjectComment.objects.create(
            project=project, author=user, kind=ProjectComment.Kind.SUBMIT, text=text)
        notify_review(comment, [*_testers(), *_admins()], 'Проект на проверку',
                      f'{project.worker} отправил проект «{project.name}» на проверку.')
        return self._respond(project)

    @action(detail=True, methods=['post'])
    def review(self, request, pk=None):
        """Любой тестировщик (или админ) принимает проект или возвращает его.

        Решает тот, кто успел первым: второй получит «проект уже не на проверке».
        """
        project = self.get_object()
        user = request.user
        if not (user.is_admin or user.is_tester):
            return Response({'detail': 'Проверять проекты могут только тестировщики.'},
                            status=status.HTTP_403_FORBIDDEN)
        if project.worker_id == user.id and not user.is_admin:
            return Response({'detail': 'Свой проект проверять нельзя — его проверит другой тестировщик.'},
                            status=status.HTTP_403_FORBIDDEN)
        decision = request.data.get('decision')
        text = (request.data.get('text') or '').strip()

        if decision == 'accept':
            changes = {'review_status': ReviewStatus.ACCEPTED}
            kind, title = ProjectComment.Kind.ACCEPT, 'Проект принят'
            message = f'{user} принял проект «{project.name}».'
        elif decision == 'return':
            if not text:
                return bad_request('Опишите недостатки — без этого вернуть проект нельзя.')
            changes = {'review_status': ReviewStatus.RETURNED, 'finished_date': None}  # сдача не засчитана
            kind, title = ProjectComment.Kind.RETURN, 'Проект возвращён'
            message = f'{user} вернул проект «{project.name}» на доработку.'
        else:
            return bad_request('Укажите решение: принять или вернуть.')

        # условное обновление: если два тестировщика нажмут одновременно, сработает только первый
        updated = Project.objects.filter(pk=project.pk, review_status=ReviewStatus.REVIEW).update(
            reviewer=user, **changes)
        if not updated:
            project.refresh_from_db()
            if project.review_status == ReviewStatus.ACCEPTED:
                return bad_request(f'Проект уже принят ({project.reviewer or "другой тестировщик"}).')
            return bad_request('Проект сейчас не на проверке.')
        comment = ProjectComment.objects.create(project=project, author=user, kind=kind, text=text)
        notify_review(comment, [project.worker, *_admins()], title, message)
        return self._respond(project)

    @action(detail=True, methods=['post'])
    def comment(self, request, pk=None):
        """Обычный комментарий в переписке по проекту."""
        project = self.get_object()  # queryset уже отсекает чужие проекты
        text = (request.data.get('text') or '').strip()
        if not text:
            return bad_request('Комментарий пустой.')
        comment = ProjectComment.objects.create(project=project, author=request.user, text=text)
        # пишет рабочий — узнают тестировщики (тот, кто проверял, или все); пишут ему — узнаёт рабочий
        if request.user.id == project.worker_id:
            recipients = [project.reviewer] if project.reviewer_id else list(_testers())
        else:
            recipients = [project.worker]
        notify_review(comment, recipients, 'Новый комментарий',
                      f'{request.user} написал в проекте «{project.name}»: {text[:120]}')
        return self._respond(project)

    @action(detail=True, methods=['post'])
    def add_payment(self, request, pk=None):
        """Оплата клиента: любая часть цены, остаток долга уменьшается."""
        with transaction.atomic():
            project = self.get_object()
            ser = AddPaymentSerializer(data=request.data, context={'project': project})
            validate_or_raise(ser)
            data = ser.validated_data
            Payment.objects.create(project=project, kind=PaymentKind.PAYMENT, amount=data['amount'],
                                   date=data.get('date') or timezone.localdate(),
                                   note=data.get('note', ''), created_by=request.user)
        return self._respond(project, status.HTTP_201_CREATED)

    @action(detail=True, methods=['post'])
    def pay_worker(self, request, pk=None):
        """Выплата рабочему: долг перед рабочим уменьшается, деньги списываются из корзины."""
        with transaction.atomic():
            project = self.get_object()
            ser = WorkerPayoutCreateSerializer(data=request.data, context={'project': project})
            validate_or_raise(ser)
            data = ser.validated_data
            WorkerPayout.objects.create(project=project, worker=project.worker, amount=data['amount'],
                                        date=data.get('date') or timezone.localdate(),
                                        paid_from=data['paid_from'], note=data.get('note', ''),
                                        created_by=request.user)
        return self._respond(project, status.HTTP_201_CREATED)

    @action(detail=True, methods=['delete'], url_path=r'payments/(?P<payment_id>\d+)')
    def delete_payment(self, request, pk=None, payment_id=None):
        """Удалить ошибочно внесённую оплату (если её деньги ещё не потрачены)."""
        project = self.get_object()
        payment = project.payments.filter(pk=payment_id).first()
        if not payment:
            return Response({'detail': 'Оплата не найдена.'}, status=status.HTTP_404_NOT_FOUND)
        balances = fund_balances()
        shares = {Bucket.FUND20: payment.fund20_amount, Bucket.FUND5: payment.fund5_amount,
                  Bucket.COMPANY: payment.company_amount}
        for bucket, share in shares.items():
            if balances[bucket]['balance'] - share < 0:
                return bad_request('Деньги из этой оплаты уже потрачены (серверы или выплаты рабочим) — '
                                    'удалить её нельзя, иначе баланс уйдёт в минус.')
        payment.delete()
        return self._respond(project)

    @action(detail=True, methods=['delete'], url_path=r'payouts/(?P<payout_id>\d+)')
    def delete_payout(self, request, pk=None, payout_id=None):
        """Удалить ошибочно внесённую выплату рабочему (деньги возвращаются в корзину)."""
        project = self.get_object()
        deleted, _ = project.payouts.filter(pk=payout_id).delete()
        if not deleted:
            return Response({'detail': 'Выплата не найдена.'}, status=status.HTTP_404_NOT_FOUND)
        return self._respond(project)

    @action(detail=True, methods=['post'])
    def complete(self, request, pk=None):
        """Завершить проект: перевести статус в Завершён.

        Если рабочий ещё не отметил сдачу — датой сдачи считается сегодня.
        """
        project = self.get_object()
        project.status = ProjectStatus.DONE
        if not project.finished_date:
            project.finished_date = timezone.localdate()
        project.save()
        return self._respond(project)

    @action(detail=True, methods=['post'])
    def finish(self, request, pk=None):
        """Админ отмечает фактическую дату сдачи проекта (рабочий сдаёт через проверку).

        Сравнивается с дедлайном → раньше / вовремя / позже. `clear: true` — снять отметку.
        """
        project = self.get_object()
        if not request.user.is_admin and project.worker_id != request.user.id:
            return Response({'detail': 'Нет доступа к этому проекту'},
                            status=status.HTTP_403_FORBIDDEN)
        if not request.user.is_admin:
            return bad_request('Сдача проекта идёт через проверку — отправьте проект тестировщикам.')
        ser = FinishSerializer(data=request.data, context={'project': project})
        validate_or_raise(ser)
        if ser.validated_data['clear']:
            project.finished_date = None
        else:
            project.finished_date = ser.validated_data.get('date') or timezone.localdate()
        project.save()
        return self._respond(project)

    @action(detail=True, methods=['post'])
    def pay_monthly(self, request, pk=None):
        """Отметить ежемесячную оплату как полученную и сдвинуть срок на месяц вперёд."""
        project = self.get_object()
        if not project.has_monthly:
            return Response({'detail': 'Проект без ежемесячной оплаты'},
                            status=status.HTTP_400_BAD_REQUEST)
        ser = MonthlyPaymentSerializer(data=request.data, context={'project': project})
        validate_or_raise(ser)
        Payment.objects.create(
            project=project, kind=PaymentKind.MONTHLY, amount=ser.validated_data['amount'])
        project.monthly_next_due = project.next_monthly_due()
        project.save()
        return self._respond(project)

    @action(detail=False, methods=['get'])
    def due_monthly(self, request):
        """Проекты с приближающейся/наступившей ежемесячной оплатой (вкладка продления)."""
        today = timezone.localdate()
        qs = Project.objects.filter(
            has_monthly=True, status=ProjectStatus.ACTIVE)
        data = []
        for p in qs:
            if not p.monthly_next_due:
                continue
            item = ProjectSerializer(p).data
            item['days_left'] = (p.monthly_next_due - today).days
            data.append(item)
        data.sort(key=lambda x: x['days_left'])
        return Response(data)


# --------------------------------------------------------------------------- #
#  Серверы
# --------------------------------------------------------------------------- #
class ServerViewSet(viewsets.ModelViewSet):
    serializer_class = ServerSerializer
    permission_classes = [IsAdmin]
    queryset = Server.objects.select_related('project').prefetch_related('renewals')

    def get_queryset(self):
        refresh_server_statuses()
        return super().get_queryset()

    @action(detail=True, methods=['post'])
    def renew(self, request, pk=None):
        """Продлить сервер на N месяцев (или дней); платит компания из выбранной корзины или клиент."""
        server = self.get_object()
        ser = RenewSerializer(data=request.data)
        validate_or_raise(ser)
        data = ser.validated_data
        base = max(server.expiry_date, timezone.localdate())
        new_expiry = term_end(base, data.get('months'), data.get('days'))
        ServerRenewal.objects.create(
            server=server, months=data.get('months'), days=(new_expiry - base).days, new_expiry=new_expiry,
            amount=data['amount'], paid_by=data['paid_by'], paid_from=data['paid_from'])
        server.expiry_date = new_expiry
        server.status = ServerStatus.ACTIVE
        server.save()
        return Response(ServerSerializer(server).data)


# --------------------------------------------------------------------------- #
#  Финансы
# --------------------------------------------------------------------------- #
class ExpenseViewSet(viewsets.ModelViewSet):
    """Расходы компании (только админ). Фильтры: ?from=&to=&category=&paid_from=&q=."""
    serializer_class = ExpenseSerializer
    permission_classes = [IsAdmin]

    def get_queryset(self):
        qs = Expense.objects.select_related('project', 'created_by')
        p = self.request.query_params
        start, end = _date_param(p.get('from')), _date_param(p.get('to'))
        if start:
            qs = qs.filter(date__gte=start)
        if end:
            qs = qs.filter(date__lte=end)
        if p.get('category') in ExpenseCategory.values:
            qs = qs.filter(category=p['category'])
        if p.get('paid_from') in Bucket.values:
            qs = qs.filter(paid_from=p['paid_from'])
        if p.get('q'):
            qs = qs.filter(Q(title__icontains=p['q']) | Q(note__icontains=p['q']))
        return qs

    def perform_create(self, serializer):
        serializer.save(created_by=self.request.user)

    @action(detail=False, methods=['get'])
    def categories(self, request):
        return Response([{'value': v, 'label': l} for v, l in ExpenseCategory.choices])

    @action(detail=False, methods=['get'])
    def report(self, request):
        """Отчёт по всем расходам за период: ?from=ГГГГ-ММ-ДД&to=ГГГГ-ММ-ДД (по умолчанию — текущий месяц)."""
        today = timezone.localdate()
        start = _date_param(request.query_params.get('from')) or today.replace(day=1)
        end = _date_param(request.query_params.get('to')) or today
        if end < start:
            return bad_request('Конец периода раньше начала.')
        return Response(expense_report(start, end))


def _date_param(value):
    try:
        return Date.fromisoformat(value) if value else None
    except ValueError:
        return None


class DebtsView(APIView):
    """Кто сколько должен: клиенты компании и компания рабочим."""
    permission_classes = [IsAdmin]

    def get(self, request):
        return Response(debts_summary())


class FinanceView(APIView):
    permission_classes = [IsAdmin]

    def get(self, request):
        bucket = request.query_params.get('bucket')
        if bucket:
            return Response(finance_breakdown(bucket))
        return Response(finance_summary())


# --------------------------------------------------------------------------- #
#  История
# --------------------------------------------------------------------------- #
class HistoryView(APIView):
    permission_classes = [IsAdmin]

    def get(self, request):
        return Response(activity_log())


# --------------------------------------------------------------------------- #
#  Уведомления
# --------------------------------------------------------------------------- #
def _refresh_notifications(user):
    """Пересчёт вех при опросе колокольчика: админу — серверы/оплаты, всем — свои задачи."""
    if user.is_admin:
        generate_notifications()
    generate_task_notifications(user)
    generate_crm_notifications(user)


class NotificationViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = NotificationSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        if self.action == 'list':
            _refresh_notifications(self.request.user)
        return Notification.objects.filter(recipient=self.request.user)

    @action(detail=False, methods=['get'])
    def unread_count(self, request):
        _refresh_notifications(request.user)
        count = Notification.objects.filter(recipient=request.user, is_read=False).count()
        return Response({'count': count})

    @action(detail=True, methods=['post'])
    def mark_read(self, request, pk=None):
        n = self.get_object()
        n.is_read = True
        n.save()
        return Response({'ok': True})

    @action(detail=False, methods=['post'])
    def mark_all_read(self, request):
        Notification.objects.filter(recipient=request.user, is_read=False).update(is_read=True)
        return Response({'ok': True})


# --------------------------------------------------------------------------- #
#  Задачи (канбан)
# --------------------------------------------------------------------------- #
class TaskViewSet(viewsets.ModelViewSet):
    """Админ видит и ведёт все задачи, рабочий — только свои.

    Фильтры списка: ?assignee=<id>|me, ?project=<id>, ?status=, ?q=<поиск>.
    """
    serializer_class = TaskSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        user = self.request.user
        qs = Task.objects.select_related('assignee', 'created_by', 'project').prefetch_related('subtasks')
        if not user.is_admin:
            qs = qs.filter(assignee=user)
        params = self.request.query_params
        assignee = params.get('assignee')
        if assignee == 'me':
            qs = qs.filter(assignee=user)
        elif assignee and assignee.isdigit():
            qs = qs.filter(assignee_id=assignee)
        if params.get('project', '').isdigit():
            qs = qs.filter(project_id=params['project'])
        if params.get('status') in TaskStatus.values:
            qs = qs.filter(status=params['status'])
        if params.get('q'):
            qs = qs.filter(Q(title__icontains=params['q']) | Q(description__icontains=params['q']))
        return qs

    def perform_create(self, serializer):
        task = serializer.save()
        notify_task_assigned(task, self.request.user)

    def perform_update(self, serializer):
        before = task_snapshot(serializer.instance)
        task = serializer.save()
        if task.assignee_id != before['assignee_id']:
            notify_task_assigned(task, self.request.user)  # новому исполнителю — как о новой задаче
        else:
            notify_task_changed(task, self.request.user, describe_task_changes(before, task))

    def destroy(self, request, *args, **kwargs):
        task = self.get_object()
        if not request.user.is_admin and task.created_by_id != request.user.id:
            return Response({'detail': 'Удалить задачу, поставленную администратором, может только он.'},
                            status=status.HTTP_403_FORBIDDEN)
        notify_task_deleted(task, request.user)
        return super().destroy(request, *args, **kwargs)

    @action(detail=False, methods=['get'])
    def assignees(self, request):
        """Кому можно назначить задачу: админу — вся команда, рабочему — только себе."""
        user = request.user
        qs = User.objects.filter(is_active=True) if user.is_admin else User.objects.filter(pk=user.pk)
        return Response(UserSerializer(qs.order_by('full_name', 'username'), many=True).data)

    @action(detail=False, methods=['post'])
    def reorder(self, request):
        """Перетаскивание на доске: {status, ids:[...]} — новый порядок колонки целиком."""
        new_status = request.data.get('status')
        ids = request.data.get('ids')
        if new_status not in TaskStatus.values:
            return bad_request('Неизвестная колонка.')
        if not isinstance(ids, list) or not all(isinstance(i, int) for i in ids):
            return bad_request('Передайте список задач.')
        tasks = {t.id: t for t in self.get_queryset().filter(id__in=ids)}
        if len(tasks) != len(set(ids)):
            return bad_request('Часть задач не найдена или недоступна.')
        with transaction.atomic():
            for position, task_id in enumerate(ids):
                task = tasks[task_id]
                if task.status != new_status or task.position != position:
                    moved = task.status != new_status
                    task.status, task.position = new_status, position
                    task.save(update_fields=['status', 'position', 'completed_at', 'updated_at'])
                    if moved:  # перетащили в другую колонку — сообщаем о новом статусе
                        notify_task_changed(task, request.user, [f'статус: «{task.get_status_display()}»'])
        return Response(TaskSerializer(self.get_queryset().filter(id__in=ids), many=True,
                                       context=self.get_serializer_context()).data)

    @action(detail=False, methods=['get'])
    def report(self, request):
        """Аналитика за месяц: ?month=YYYY-MM (по умолчанию текущий)."""
        today = timezone.localdate()
        try:
            year, month = map(int, request.query_params.get('month', f'{today:%Y-%m}').split('-'))
            if not 1 <= month <= 12 or not 2000 <= year <= 2100:
                raise ValueError
        except ValueError:
            return bad_request('Месяц укажите в формате ГГГГ-ММ.')
        user = request.user
        if user.is_admin:
            # вся команда: рабочие и тестировщики + все, у кого есть задачи
            users = User.objects.filter(
                Q(role_worker=True) | Q(role_tester=True) | Q(tasks__isnull=False), is_active=True).distinct()
        else:
            users = User.objects.filter(pk=user.pk)
        return Response(task_report(year, month, users.order_by('full_name', 'username')))


class SubTaskViewSet(mixins.CreateModelMixin, mixins.UpdateModelMixin,
                     mixins.DestroyModelMixin, viewsets.GenericViewSet):
    serializer_class = SubTaskSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        qs = SubTask.objects.select_related('task')
        if not self.request.user.is_admin:
            qs = qs.filter(task__assignee=self.request.user)
        return qs

    def perform_create(self, serializer):
        task = serializer.validated_data['task']
        last = task.subtasks.order_by('-position').first()
        serializer.save(position=(last.position + 1) if last else 0)


# --------------------------------------------------------------------------- #
#  Личный план на день / неделю
# --------------------------------------------------------------------------- #
class PlanViewSet(viewsets.ModelViewSet):
    """Свой план: менять можно только свои пункты.

    Список: ?period=day|week&date=ГГГГ-ММ-ДД. Админ может посмотреть чужой план: &user=<id>.
    """
    serializer_class = PlanItemSerializer
    permission_classes = [IsAuthenticated]

    def _owner(self):
        """Чей план показываем: свой, или (только админу и только для чтения) — чужой."""
        user = self.request.user
        other = self.request.query_params.get('user')
        if other and other.isdigit() and int(other) != user.id and self.action in ('list', 'stats'):
            if not user.is_admin:
                return None
            return User.objects.filter(pk=other).first()
        return user

    def get_queryset(self):
        owner = self._owner()
        if owner is None:
            return PlanItem.objects.none()
        qs = PlanItem.objects.filter(user=owner)
        params = self.request.query_params
        period = params.get('period')
        if period in PlanPeriod.values:
            qs = qs.filter(period=period)
        date = params.get('date')
        if date:
            try:
                d = Date.fromisoformat(date)
            except ValueError:
                return qs.none()
            qs = qs.filter(date=week_start(d) if period == PlanPeriod.WEEK else d)
        return qs

    def list(self, request, *args, **kwargs):
        if self._owner() is None:
            return Response({'detail': 'Чужие планы может смотреть только администратор.'},
                            status=status.HTTP_403_FORBIDDEN)
        return super().list(request, *args, **kwargs)

    def perform_create(self, serializer):
        data = serializer.validated_data
        date = week_start(data['date']) if data.get('period') == PlanPeriod.WEEK else data['date']
        last = PlanItem.objects.filter(user=self.request.user, period=data.get('period', PlanPeriod.DAY),
                                       date=date).order_by('-position').first()
        serializer.save(user=self.request.user, position=(last.position + 1) if last else 0)

    @action(detail=False, methods=['post'])
    def carry_over(self, request):
        """Перенести невыполненные пункты в более поздний период (там создаются копии)."""
        ser = CarryOverSerializer(data=request.data)
        validate_or_raise(ser)
        period, src, dst = (ser.validated_data[k] for k in ('period', 'from_date', 'to_date'))
        undone = list(PlanItem.objects.filter(user=request.user, period=period, date=src,
                                              is_done=False, carried=False))
        if not undone:
            return bad_request('Переносить нечего — всё выполнено или уже перенесено.')
        last = PlanItem.objects.filter(user=request.user, period=period, date=dst).order_by('-position').first()
        start = (last.position + 1) if last else 0
        with transaction.atomic():
            for i, item in enumerate(undone):
                PlanItem.objects.create(user=request.user, period=period, date=dst, title=item.title, position=start + i)
                item.carried = True
                item.save(update_fields=['carried'])
        items = PlanItem.objects.filter(user=request.user, period=period, date=dst)
        return Response({'moved': len(undone), 'items': PlanItemSerializer(items, many=True).data})

    @action(detail=False, methods=['get'])
    def stats(self, request):
        """Статистика выполнения плана (своего или — админу — чужого: ?user=<id>)."""
        owner = self._owner()
        if owner is None:
            return Response({'detail': 'Чужую статистику может смотреть только администратор.'},
                            status=status.HTTP_403_FORBIDDEN)
        return Response(plan_stats(owner))

    @action(detail=False, methods=['get'])
    def team(self, request):
        """Сводка по команде за текущую неделю — только админу."""
        if not request.user.is_admin:
            return Response({'detail': 'Только для администратора.'}, status=status.HTTP_403_FORBIDDEN)
        return Response(team_plans())


# --------------------------------------------------------------------------- #
#  Дашборд рабочего
# --------------------------------------------------------------------------- #
class WorkerDashboardView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        user = request.user
        projects = list(Project.objects.filter(worker=user).select_related('worker', 'reviewer').prefetch_related(
            'payments', 'payouts__worker', 'servers', 'comments__author'))
        return Response({
            'user': UserSerializer(user).data,
            'total_earned': worker_earnings(user),
            'total_owed': sum((p.worker_debt for p in projects), 0),
            'projects': WorkerProjectSerializer(projects, many=True).data,
        })


# --------------------------------------------------------------------------- #
#  Настройки
# --------------------------------------------------------------------------- #
class SettingsView(APIView):
    permission_classes = [IsAdmin]

    def get(self, request):
        settings = GlobalSettings.load()
        return Response(GlobalSettingsSerializer(settings).data)

    def put(self, request):
        settings = GlobalSettings.load()
        serializer = GlobalSettingsSerializer(settings, data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)


# --------------------------------------------------------------------------- #
#  Публичный сайт (без входа): список рабочих и заявка клиента
# --------------------------------------------------------------------------- #
class PublicTaskThrottle(AnonRateThrottle):
    """Не больше N задач с одного IP в час — защита от спама."""
    scope = 'public_tasks'


class PublicSiteView(APIView):
    """Всё для главной страницы: проекты и рабочие (только публичные поля)."""
    # без аутентификации: просроченный токен в браузере не должен ломать публичную страницу
    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request):
        return Response({
            'projects': PublicProjectSerializer(public_projects().select_related('worker'), many=True).data,
            'workers': PublicWorkerSerializer(public_workers(), many=True).data,
        })


PUBLIC_TASKS_LIMIT = 200


class PublicTaskView(APIView):
    """Заказчик без входа: смотрит задачи, поставленные с сайта, и ставит новую рабочему.

    В списке — только задачи с сайта (у них есть заказчик) и только по проектам, открытым на сайте:
    внутренние задачи команды наружу не попадают. ?project=<id> — задачи одного проекта.
    """
    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request):
        qs = (Task.objects.filter(project__in=public_projects(), from_site=True)
              .select_related('project', 'assignee').order_by('-created_at'))
        project = request.query_params.get('project', '')
        if project.isdigit():
            qs = qs.filter(project_id=project)
        return Response(PublicTaskListSerializer(qs[:PUBLIC_TASKS_LIMIT], many=True).data)

    def post(self, request):
        serializer = PublicTaskSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        # лимит считаем только по прошедшим проверку задачам: опечатки в форме не блокируют человека
        throttle = PublicTaskThrottle()
        if not throttle.allow_request(request, self):
            self.throttled(request, throttle.wait())
        if serializer.validated_data.get('website'):
            # бот заполнил скрытое поле — делаем вид, что всё хорошо, но не сохраняем
            return Response({'id': 0}, status=status.HTTP_201_CREATED)
        task = serializer.save()
        notify_client_task(task)
        return Response({'id': task.id}, status=status.HTTP_201_CREATED)


# --------------------------------------------------------------------------- #
#  CRM: клиенты и воронка
# --------------------------------------------------------------------------- #
class ClientViewSet(viewsets.ModelViewSet):
    """Клиенты (CRM), только админ.

    Список: ?status=new|contacted|meeting|proposal|won|lost, ?responsible=<id>|me, ?q=<поиск по имени,
    телефону, e-mail, контакту>, ?source=. Карточка (GET /clients/{id}/) — с историей и проектами.
    """
    permission_classes = [IsAdmin]

    def get_serializer_class(self):
        return ClientDetailSerializer if self.action == 'retrieve' else ClientSerializer

    def get_queryset(self):
        qs = Client.objects.select_related('responsible').prefetch_related('projects__payments')
        if self.action == 'retrieve':
            qs = qs.prefetch_related('activities__author')
        p = self.request.query_params
        if p.get('status') in ClientStatus.values:
            qs = qs.filter(status=p['status'])
        if p.get('responsible') == 'me':
            qs = qs.filter(responsible=self.request.user)
        elif (p.get('responsible') or '').isdigit():
            qs = qs.filter(responsible_id=p['responsible'])
        if p.get('source'):
            qs = qs.filter(source=p['source'])
        if p.get('q'):
            # поиск в Python: SQLite не ищет кириллицу без учёта регистра
            q = p['q'].strip().casefold()
            fields = ('name', 'phone', 'email', 'contact_person', 'messenger', 'note')
            ids = [c.id for c in Client.objects.only(*fields)
                   if any(q in (getattr(c, f) or '').casefold() for f in fields)]
            qs = qs.filter(id__in=ids)
        return qs

    # удаление клиента: его проекты остаются (с именем и телефоном), просто отвязываются от карточки

    @action(detail=False, methods=['post'])
    def move(self, request):
        """Перетаскивание по воронке: {status, ids:[...]} — новый порядок колонки целиком."""
        new_status = request.data.get('status')
        ids = request.data.get('ids')
        if new_status not in ClientStatus.values:
            return bad_request('Неизвестный статус.')
        if not isinstance(ids, list) or not all(isinstance(i, int) for i in ids):
            return bad_request('Передайте список клиентов.')
        clients = {c.id: c for c in Client.objects.filter(id__in=ids)}
        if len(clients) != len(set(ids)):
            return bad_request('Часть клиентов не найдена.')
        moved_to_lost = [c for c in clients.values() if c.status != new_status and new_status == ClientStatus.LOST]
        if moved_to_lost and any(not c.lost_reason.strip() for c in moved_to_lost):
            return bad_request('Для статуса «Отказ» укажите причину — откройте карточку клиента.')
        now = timezone.now()
        with transaction.atomic():
            for position, cid in enumerate(ids):
                c = clients[cid]
                old = c.status
                if old != new_status:
                    c.status, c.status_changed_at = new_status, now
                    record_status_change(c, old, new_status, request.user)
                c.position = position
                c.save(update_fields=['status', 'status_changed_at', 'position', 'updated_at'])
        qs = self.get_queryset().filter(id__in=ids)
        return Response(ClientSerializer(qs, many=True, context=self.get_serializer_context()).data)

    @action(detail=True, methods=['post'])
    def notes(self, request, pk=None):
        """Запись в историю клиента: {kind: note|call|meeting, text, next_contact?}."""
        client = self.get_object()
        ser = ClientActivitySerializer(data=request.data)
        validate_or_raise(ser)
        ser.save(client=client, author=request.user)
        next_contact = request.data.get('next_contact')
        if next_contact is not None:
            client.next_contact = _date_param(next_contact)
            client.save(update_fields=['next_contact', 'updated_at'])
        client = self.get_queryset().prefetch_related('activities__author').get(pk=client.pk)
        return Response(ClientDetailSerializer(client, context=self.get_serializer_context()).data,
                        status=status.HTTP_201_CREATED)

    @action(detail=False, methods=['get'])
    def stats(self, request):
        """Воронка: сколько клиентов в каждом статусе, сумма бюджетов, конверсия в договор."""
        rows = {s: {'status': s, 'label': l, 'count': 0, 'budget': 0} for s, l in ClientStatus.choices}
        for c in Client.objects.only('status', 'budget'):
            rows[c.status]['count'] += 1
            rows[c.status]['budget'] += float(c.budget or 0)
        won, lost = rows[ClientStatus.WON]['count'], rows[ClientStatus.LOST]['count']
        closed = won + lost
        return Response({
            'by_status': list(rows.values()),
            'total': sum(r['count'] for r in rows.values()),
            'conversion': round(won * 100 / closed) if closed else None,
            'to_contact_today': Client.objects.filter(next_contact__lte=timezone.localdate())
                                .exclude(status__in=[ClientStatus.WON, ClientStatus.LOST]).count(),
        })

    @action(detail=False, methods=['get'])
    def choices(self, request):
        """Справочники для формы: статусы и источники."""
        from .models import ClientSource
        return Response({
            'statuses': [{'value': v, 'label': l} for v, l in ClientStatus.choices],
            'sources': [{'value': v, 'label': l} for v, l in ClientSource.choices],
        })


# --------------------------------------------------------------------------- #
#  API-ключи для ИИ и интеграций
# --------------------------------------------------------------------------- #
class ApiKeyViewSet(mixins.ListModelMixin, mixins.CreateModelMixin, mixins.DestroyModelMixin,
                    viewsets.GenericViewSet):
    """Свои API-ключи (только админ). Создание возвращает ключ один раз — в поле `key`.

    DELETE отзывает ключ: он перестаёт работать сразу, запись остаётся в списке для истории.
    """
    serializer_class = ApiKeySerializer
    permission_classes = [IsAdmin]

    def get_queryset(self):
        return ApiKey.objects.filter(user=self.request.user).select_related('user')

    def create(self, request, *args, **kwargs):
        if isinstance(request.auth, ApiKey):
            return Response({'detail': 'Новые ключи создаются только из приложения, не по API-ключу.'},
                            status=status.HTTP_403_FORBIDDEN)
        ser = self.get_serializer(data=request.data)
        validate_or_raise(ser)
        obj, raw = ApiKey.issue(request.user, ser.validated_data['name'], ser.validated_data.get('read_only', False))
        data = ApiKeySerializer(obj).data
        data['key'] = raw  # показывается один раз
        return Response(data, status=status.HTTP_201_CREATED)

    def destroy(self, request, *args, **kwargs):
        key = self.get_object()
        if key.revoked_at is None:
            key.revoked_at = timezone.now()
            key.save(update_fields=['revoked_at'])
        return Response(status=status.HTTP_204_NO_CONTENT)


# --------------------------------------------------------------------------- #
#  Push-уведомления на телефон
# --------------------------------------------------------------------------- #
class PushView(APIView):
    """GET — включён ли push и публичный ключ сервера; POST — подписать это устройство;
    DELETE — отписать устройство ({endpoint})."""
    permission_classes = [IsAuthenticated]

    def get(self, request):
        from . import push
        return Response({
            'enabled': push.enabled(),
            'public_key': settings.VAPID_PUBLIC_KEY if push.enabled() else None,
            'devices': PushSubscription.objects.filter(user=request.user).count(),
        })

    def post(self, request):
        data = request.data or {}
        endpoint = (data.get('endpoint') or '').strip()
        keys = data.get('keys') or {}
        if not endpoint.startswith('https://') or not keys.get('p256dh') or not keys.get('auth'):
            return bad_request('Неверные данные подписки.')
        # устройство одно — если раньше на нём был другой пользователь, подписка переходит к текущему
        PushSubscription.objects.update_or_create(endpoint=endpoint, defaults={
            'user': request.user, 'p256dh': keys['p256dh'], 'auth': keys['auth'],
            'user_agent': request.META.get('HTTP_USER_AGENT', '')[:300],
        })
        return Response({'ok': True}, status=status.HTTP_201_CREATED)

    def delete(self, request):
        endpoint = (request.data or {}).get('endpoint') or request.query_params.get('endpoint') or ''
        PushSubscription.objects.filter(user=request.user, endpoint=endpoint).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def push_test(request):
    """Тестовое уведомление на все устройства текущего пользователя."""
    from . import push
    if not push.enabled():
        return bad_request('Push-уведомления на сервере не настроены.')
    if not PushSubscription.objects.filter(user=request.user).exists():
        return bad_request('На этом аккаунте нет устройств с включёнными уведомлениями.')
    push.send_to_user(request.user, 'IT HubPro', 'Уведомления работают — так будут приходить новые задачи.',
                      url='/#/tasks', tag='push-test')
    return Response({'ok': True})
