from datetime import timedelta
from decimal import Decimal

from django.db import transaction
from django.utils import timezone
from rest_framework import serializers
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer

from .models import (
    ApiKey, Client, ClientActivity, ClientSource, ClientStatus,
    Bucket, Expense, GlobalSettings, Notification, Payer, Payment, PaymentKind,
    Project, PlanItem, ProjectComment, ProjectStatus, ReviewStatus, Server, ServerRenewal, SubTask, Task,
    TaskPriority, TaskStatus, User, WorkerPayout, money, term_end,
)


def field_error(field: str, message: str):
    """Ошибка по полю + готовое сообщение `detail` для показа пользователю."""
    return serializers.ValidationError({field: [message], 'detail': message})


def bucket_name(bucket: str) -> str:
    """Название «корзины» с учётом пользовательских названий фондов."""
    settings = GlobalSettings.load()
    return {
        Bucket.FUND20: settings.fund1_name,
        Bucket.FUND5: settings.fund2_name,
    }.get(bucket, Bucket(bucket).label if bucket in Bucket.values else bucket)


def check_balance(bucket: str, amount, refund=Decimal('0'), field='amount'):
    """Не даём уйти в минус: расход из корзины не больше её баланса.

    `refund` — сумма, которая вернётся в корзину (при редактировании старого расхода).
    """
    from .services import bucket_balance
    if not amount or amount <= 0:
        return
    available = bucket_balance(bucket) + refund
    if amount > available:
        tenge = lambda v: f'{v:,.0f} ₸'.replace(',', ' ')
        raise field_error(field, (
            f'Недостаточно средств в «{bucket_name(bucket)}»: '
            f'доступно {tenge(available)}, нужно {tenge(amount)}.'
        ))


def validate_project_dates(attrs, instance=None):
    """Дедлайн и бета не раньше старта; бета не позже дедлайна."""
    def get(name):
        if name in attrs:
            return attrs[name]
        return getattr(instance, name, None) if instance else None

    start, deadline, beta = get('start_date'), get('deadline_date'), get('beta_date')
    if start and deadline and deadline < start:
        raise field_error('deadline_date', 'Дедлайн не может быть раньше даты начала.')
    if beta and start and beta < start:
        raise field_error('beta_date', 'Показ беты не может быть раньше даты начала.')
    if beta and deadline and beta > deadline:
        raise field_error('beta_date', 'Показ беты не может быть позже дедлайна.')


# --------------------------------------------------------------------------- #
#  Пользователи / аутентификация
# --------------------------------------------------------------------------- #
ROLE_LABELS = dict(User.Role.choices)


def roles_display(user):
    return ', '.join(ROLE_LABELS[r] for r in user.roles)


class RolesField(serializers.MultipleChoiceField):
    """Роли списком: ["admin", "worker", "tester"] — в постоянном порядке."""

    def __init__(self, **kwargs):
        super().__init__(choices=User.Role.choices, source='*', **kwargs)

    def to_representation(self, user):
        return user.roles

    def to_internal_value(self, data):
        return {'roles': list(super().to_internal_value(data))}


class UserSerializer(serializers.ModelSerializer):
    roles = RolesField(read_only=True)
    roles_display = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = ['id', 'username', 'full_name', 'phone', 'roles', 'roles_display']

    def get_roles_display(self, obj):
        return roles_display(obj)


class MyTokenObtainPairSerializer(TokenObtainPairSerializer):
    @classmethod
    def get_token(cls, user):
        token = super().get_token(user)
        token['roles'] = user.roles
        return token

    def validate(self, attrs):
        data = super().validate(attrs)
        data['user'] = UserSerializer(self.user).data
        return data


MIN_PASSWORD = 6


def check_password_length(value):
    if len(value) < MIN_PASSWORD:
        raise serializers.ValidationError(f'Пароль — минимум {MIN_PASSWORD} символов.')
    return value


class ProfileSerializer(serializers.ModelSerializer):
    """Свой профиль: имя, телефон и смена пароля (нужен текущий пароль)."""
    current_password = serializers.CharField(write_only=True, required=False, allow_blank=True)
    new_password = serializers.CharField(write_only=True, required=False, allow_blank=True)

    class Meta:
        model = User
        fields = ['full_name', 'phone', 'current_password', 'new_password']

    def validate(self, attrs):
        new = attrs.get('new_password')
        if new:
            if len(new) < MIN_PASSWORD:
                raise serializers.ValidationError({'detail': f'Новый пароль — минимум {MIN_PASSWORD} символов.'})
            if not self.instance.check_password(attrs.get('current_password') or ''):
                raise serializers.ValidationError({'detail': 'Текущий пароль указан неверно.'})
        return attrs

    def update(self, instance, validated_data):
        new = validated_data.pop('new_password', None)
        validated_data.pop('current_password', None)
        for k, v in validated_data.items():
            setattr(instance, k, v)
        if new:
            instance.set_password(new)
        instance.save()
        return instance


class UserManageSerializer(serializers.ModelSerializer):
    """Управление пользователями (админ). Роли совмещаются в любом сочетании."""
    password = serializers.CharField(write_only=True, required=False, allow_blank=True)
    roles = RolesField()
    roles_display = serializers.SerializerMethodField()
    projects_count = serializers.SerializerMethodField()
    reviewed_count = serializers.SerializerMethodField()
    total_earned = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = ['id', 'username', 'full_name', 'phone', 'roles', 'roles_display', 'password',
                  'specialty', 'about', 'show_on_site',
                  'projects_count', 'reviewed_count', 'total_earned']

    def get_roles_display(self, obj):
        return roles_display(obj)

    def get_projects_count(self, obj):
        return obj.projects.count()

    def get_reviewed_count(self, obj):
        return obj.reviewed_projects.count()

    def get_total_earned(self, obj):
        from .services import worker_earnings
        return worker_earnings(obj)

    def validate_password(self, value):
        return check_password_length(value) if value else value

    def validate(self, attrs):
        if self.instance is None and not attrs.get('password'):
            raise serializers.ValidationError({'password': ['Укажите пароль.']})
        roles = attrs.get('roles')
        if roles is None and self.instance is None:
            raise serializers.ValidationError({'detail': 'Выберите хотя бы одну роль.'})
        if roles is not None:
            if not roles:
                raise serializers.ValidationError({'detail': 'Выберите хотя бы одну роль.'})
            user = self.instance
            if user is not None:
                if user.is_worker and User.Role.WORKER not in roles and user.projects.exists():
                    raise serializers.ValidationError(
                        {'detail': 'У пользователя есть проекты — роль «Рабочий» снять нельзя.'})
                request = self.context.get('request')
                if request and user.id == request.user.id and User.Role.ADMIN not in roles:
                    raise serializers.ValidationError({'detail': 'Нельзя снять роль админа с самого себя.'})
        return attrs

    def create(self, validated_data):
        password = validated_data.pop('password')
        roles = validated_data.pop('roles')
        user = User(**validated_data)
        user.set_roles(roles)
        user.set_password(password)
        user.save()
        return user

    def update(self, instance, validated_data):
        password = validated_data.pop('password', None)
        roles = validated_data.pop('roles', None)
        for k, v in validated_data.items():
            setattr(instance, k, v)
        if roles is not None:
            instance.set_roles(roles)
        if password:
            instance.set_password(password)
        instance.save()
        return instance


# --------------------------------------------------------------------------- #
#  Платежи
# --------------------------------------------------------------------------- #
class PaymentSerializer(serializers.ModelSerializer):
    kind_display = serializers.CharField(source='get_kind_display', read_only=True)
    created_by_name = serializers.SerializerMethodField()

    class Meta:
        model = Payment
        fields = ['id', 'project', 'kind', 'kind_display', 'amount', 'date', 'note',
                  'fund20_amount', 'fund5_amount', 'company_amount', 'created_by_name', 'created_at']
        read_only_fields = fields

    def get_created_by_name(self, obj):
        return str(obj.created_by) if obj.created_by else None


class WorkerPayoutSerializer(serializers.ModelSerializer):
    worker_name = serializers.SerializerMethodField()
    paid_from_display = serializers.CharField(source='get_paid_from_display', read_only=True)

    class Meta:
        model = WorkerPayout
        fields = ['id', 'project', 'worker', 'worker_name', 'amount', 'date', 'paid_from',
                  'paid_from_display', 'note', 'created_at']
        read_only_fields = fields

    def get_worker_name(self, obj):
        return str(obj.worker)


def validate_not_future(value):
    if value and value > timezone.localdate():
        raise serializers.ValidationError('Дата не может быть в будущем.')
    return value


def _tenge(v) -> str:
    return f'{v:,.0f} ₸'.replace(',', ' ')


class AddPaymentSerializer(serializers.Serializer):
    """Оплата клиента в счёт цены проекта — любая часть, но не больше остатка долга."""
    amount = serializers.DecimalField(max_digits=14, decimal_places=2, min_value=Decimal('0.01'), label='Сумма')
    date = serializers.DateField(required=False, allow_null=True, label='Дата оплаты',
                                 validators=[validate_not_future])
    note = serializers.CharField(required=False, allow_blank=True, max_length=255, label='Комментарий')

    def validate_amount(self, amount):
        project = self.context['project']
        if project.debt <= 0:
            raise serializers.ValidationError('Проект уже полностью оплачен.')
        if amount > project.debt:
            raise serializers.ValidationError(
                f'Остаток долга по проекту {_tenge(project.debt)} — нельзя принять больше.')
        return amount


class WorkerPayoutCreateSerializer(serializers.Serializer):
    """Выплата рабочему: не больше, чем мы ему ещё должны, и не больше, чем есть в корзине."""
    amount = serializers.DecimalField(max_digits=14, decimal_places=2, min_value=Decimal('0.01'), label='Сумма')
    date = serializers.DateField(required=False, allow_null=True, label='Дата выплаты',
                                 validators=[validate_not_future])
    paid_from = serializers.ChoiceField(choices=Bucket.choices, default=Bucket.COMPANY, label='Оплачено из')
    note = serializers.CharField(required=False, allow_blank=True, max_length=255, label='Комментарий')

    def validate_amount(self, amount):
        project = self.context['project']
        if project.worker_debt <= 0:
            raise serializers.ValidationError('Рабочему по этому проекту уже всё выплачено.')
        if amount > project.worker_debt:
            raise serializers.ValidationError(
                f'Рабочему осталось выплатить {_tenge(project.worker_debt)} — нельзя выплатить больше. '
                f'Если договорились о большей сумме, измените «Должны рабочему» в проекте.')
        return amount

    def validate(self, attrs):
        check_balance(attrs['paid_from'], attrs['amount'])
        return attrs


class MonthlyPaymentSerializer(serializers.Serializer):
    amount = serializers.DecimalField(max_digits=14, decimal_places=2, min_value=Decimal('0.01'),
                                      required=False, allow_null=True, label='Сумма')

    def validate(self, attrs):
        amount = attrs.get('amount') or self.context['project'].monthly_amount
        if not amount or amount <= 0:
            raise field_error('amount', 'Не указана сумма ежемесячной оплаты — задайте её в проекте или передайте сумму.')
        attrs['amount'] = money(amount)
        return attrs


class FinishSerializer(serializers.Serializer):
    clear = serializers.BooleanField(default=False)
    date = serializers.DateField(required=False, allow_null=True, label='Дата сдачи')

    def validate_date(self, value):
        project = self.context['project']
        if value and value < project.start_date:
            raise serializers.ValidationError('Дата сдачи не может быть раньше даты начала проекта.')
        if value and value > timezone.localdate():
            raise serializers.ValidationError('Дата сдачи не может быть в будущем.')
        return value


def validate_term(attrs, months_key='months', days_key='days', field='months'):
    """Срок: месяцы (1, 3, 6, 12…) или дни — что-то одно обязательно."""
    if not attrs.get(months_key) and not attrs.get(days_key):
        raise field_error(field, 'Укажите срок: на сколько месяцев или дней.')


class RenewSerializer(serializers.Serializer):
    months = serializers.IntegerField(min_value=1, max_value=60, required=False, allow_null=True, label='Месяцев')
    days = serializers.IntegerField(min_value=1, required=False, allow_null=True, label='Количество дней')
    amount = serializers.DecimalField(max_digits=14, decimal_places=2, min_value=Decimal('0'),
                                      default=Decimal('0'), label='Стоимость')
    paid_by = serializers.ChoiceField(choices=Payer.choices, default=Payer.COMPANY, label='Кто платит')
    paid_from = serializers.ChoiceField(choices=Bucket.choices, default=Bucket.COMPANY, label='Оплачено из')

    def validate(self, attrs):
        validate_term(attrs)
        if attrs['paid_by'] == Payer.COMPANY:
            check_balance(attrs['paid_from'], attrs['amount'])
        return attrs


class ServerRenewalSerializer(serializers.ModelSerializer):
    class Meta:
        model = ServerRenewal
        fields = ['id', 'server', 'date', 'months', 'days', 'new_expiry', 'amount', 'paid_by', 'paid_from', 'created_at']
        read_only_fields = ['new_expiry']


class ServerSerializer(serializers.ModelSerializer):
    days_left = serializers.IntegerField(read_only=True)
    paid_from_display = serializers.CharField(source='get_paid_from_display', read_only=True)
    paid_by_display = serializers.CharField(source='get_paid_by_display', read_only=True)
    project_name = serializers.CharField(source='project.name', read_only=True, default=None)
    renewals = ServerRenewalSerializer(many=True, read_only=True)
    # логин/пароль можно указать позже — не блокируем покупку
    login = serializers.CharField(required=False, allow_blank=True, default='')
    password = serializers.CharField(required=False, allow_blank=True, default='')

    class Meta:
        model = Server
        fields = ['id', 'label', 'login', 'password', 'project', 'project_name',
                  'purchase_date', 'months', 'days', 'expiry_date', 'amount', 'paid_by', 'paid_by_display',
                  'paid_from', 'paid_from_display', 'status', 'days_left', 'renewals', 'created_at']
        read_only_fields = ['expiry_date', 'status']
        extra_kwargs = {
            'months': {'min_value': 1, 'max_value': 60},
            'days': {'min_value': 1, 'required': False},
            'amount': {'min_value': Decimal('0')},
            'paid_from': {'required': False},
        }

    def validate(self, attrs):
        inst = self.instance
        if not inst:
            validate_term(attrs)
        elif 'months' in attrs and attrs['months'] and 'days' not in attrs:
            attrs['days'] = None  # срок задан месяцами — дни пересчитаются
        payer = attrs.get('paid_by', inst.paid_by if inst else Payer.COMPANY)
        bucket = attrs.get('paid_from', inst.paid_from if inst else Bucket.COMPANY)
        attrs.setdefault('paid_from', bucket)
        amount = attrs.get('amount', inst.amount if inst else Decimal('0'))
        if payer == Payer.COMPANY:
            # при редактировании старая сумма возвращается в ту же корзину
            refund = inst.amount if inst and inst.paid_by == Payer.COMPANY and inst.paid_from == bucket else Decimal('0')
            if not inst or {'amount', 'paid_from', 'paid_by'} & set(attrs):
                check_balance(bucket, amount, refund)
        return attrs

    @staticmethod
    def _term(purchase, months, days):
        end = term_end(purchase, months, days)
        return end, (end - purchase).days

    def create(self, validated_data):
        purchase = validated_data['purchase_date']
        end, days = self._term(purchase, validated_data.get('months'), validated_data.get('days'))
        validated_data.update(expiry_date=end, days=days)
        return super().create(validated_data)

    def update(self, instance, validated_data):
        # изменили дату покупки/срок — сдвигаем окончание на ту же разницу
        # (уже сделанные продления сохраняются)
        old_end = term_end(instance.purchase_date, instance.months, instance.days)
        months = validated_data.get('months', instance.months)
        days = validated_data.get('days', instance.days)
        if 'days' in validated_data and validated_data['days'] and 'months' not in validated_data:
            months = None  # перешли на срок в днях
            validated_data['months'] = None
        new_end, new_days = self._term(validated_data.get('purchase_date', instance.purchase_date), months, days)
        validated_data['days'] = new_days
        if new_end != old_end:
            validated_data['expiry_date'] = instance.expiry_date + (new_end - old_end)
        return super().update(instance, validated_data)


# --------------------------------------------------------------------------- #
#  Проекты
# --------------------------------------------------------------------------- #
def validate_amounts(attrs):
    """Сумма проекта и сумма рабочему необязательны, но не могут быть отрицательными."""
    for field in ('price', 'worker_amount', 'monthly_amount'):
        value = attrs.get(field)
        if value is not None and value < 0:
            raise serializers.ValidationError({'detail': 'Сумма не может быть отрицательной.'})


def validate_fund_rates(attrs, instance=None):
    """Ставки фондов проекта: каждая 0–100, в сумме не больше 100."""
    total = Decimal('0')
    for field in ('fund1_rate', 'fund2_rate'):
        rate = attrs.get(field, getattr(instance, field, None))
        if rate is None:
            continue
        if rate < 0 or rate > 100:
            raise serializers.ValidationError({'detail': 'Процент фонда должен быть от 0 до 100.'})
        total += rate
    if total > 100:
        raise serializers.ValidationError({'detail': 'Проценты фондов в сумме не могут быть больше 100.'})
    return attrs


class CommentSerializer(serializers.ModelSerializer):
    kind_display = serializers.CharField(source='get_kind_display', read_only=True)
    author_name = serializers.SerializerMethodField()
    author_role = serializers.SerializerMethodField()

    class Meta:
        model = ProjectComment
        fields = ['id', 'kind', 'kind_display', 'text', 'author', 'author_name', 'author_role', 'created_at']

    def get_author_name(self, obj):
        return str(obj.author) if obj.author_id else 'Удалённый пользователь'

    def get_author_role(self, obj):
        # в каком качестве человек писал: рабочий своего проекта, тестировщик или админ
        author = obj.author
        if author is None:
            return None
        if author.id == obj.project.worker_id:
            return User.Role.WORKER
        if author.is_tester:
            return User.Role.TESTER
        return User.Role.ADMIN if author.is_admin else None


MONEY = dict(max_digits=14, decimal_places=2, read_only=True)


class ProjectSerializer(serializers.ModelSerializer):
    """Проект целиком — для админа."""
    worker = serializers.PrimaryKeyRelatedField(queryset=User.with_role(User.Role.WORKER), label='Рабочий')
    worker_name = serializers.CharField(source='worker.full_name', read_only=True)
    worker_username = serializers.CharField(source='worker.username', read_only=True)
    reviewer_name = serializers.SerializerMethodField()
    review_status_display = serializers.CharField(source='get_review_status_display', read_only=True)
    comments = CommentSerializer(many=True, read_only=True)
    status_display = serializers.CharField(source='get_status_display', read_only=True)
    payments = PaymentSerializer(many=True, read_only=True)
    payouts = WorkerPayoutSerializer(many=True, read_only=True)
    servers = ServerSerializer(many=True, read_only=True)
    paid = serializers.DecimalField(**MONEY)
    debt = serializers.DecimalField(**MONEY)
    worker_paid = serializers.DecimalField(**MONEY)
    worker_debt = serializers.DecimalField(**MONEY)
    paid_percent = serializers.SerializerMethodField()
    totals = serializers.SerializerMethodField()
    deadline_status = serializers.SerializerMethodField()

    class Meta:
        model = Project
        fields = ['id', 'name', 'description', 'worker', 'worker_name', 'worker_username',
                  'reviewer', 'reviewer_name', 'review_status', 'review_status_display', 'comments',
                  'client', 'client_name', 'client_phone',
                  'price', 'paid', 'debt', 'paid_percent',
                  'worker_amount', 'worker_paid', 'worker_debt',
                  'fund1_rate', 'fund2_rate',
                  'has_monthly', 'monthly_amount', 'monthly_next_due',
                  'total_price', 'start_date', 'deadline_date', 'beta_date',
                  'finished_date', 'deadline_status',
                  'status', 'status_display', 'show_on_site',
                  'payments', 'payouts', 'servers', 'totals', 'created_at']
        read_only_fields = ['review_status', 'reviewer']
        extra_kwargs = {'price': {'min_value': Decimal('0')}, 'worker_amount': {'min_value': Decimal('0')},
                        'monthly_amount': {'min_value': Decimal('0')}}

    def validate(self, attrs):
        validate_amounts(attrs)
        validate_fund_rates(attrs, self.instance)
        validate_project_dates(attrs, self.instance)
        inst = self.instance
        if inst:
            if 'price' in attrs and attrs['price'] < inst.paid:
                raise field_error('price', f'Клиент уже оплатил {_tenge(inst.paid)} — цена не может быть меньше.')
            if 'worker_amount' in attrs and attrs['worker_amount'] < inst.worker_paid:
                raise field_error('worker_amount',
                                  f'Рабочему уже выплачено {_tenge(inst.worker_paid)} — сумма не может быть меньше.')
        return attrs

    def update(self, instance, validated_data):
        # выбрали другого клиента из CRM или поменяли имя — карточка и проект остаются связанными
        if 'client' in validated_data or 'client_name' in validated_data or 'client_phone' in validated_data:
            if 'client' not in validated_data and validated_data.get('client_name', instance.client_name) != instance.client_name:
                validated_data['client'] = None  # имя поменяли вручную — найдём или создадим карточку заново
        project = super().update(instance, validated_data)
        request = self.context.get('request')
        link_project_client(project, request.user if request else None)
        return project

    def get_reviewer_name(self, obj):
        return str(obj.reviewer) if obj.reviewer_id else None

    def get_paid_percent(self, obj):
        if obj.price <= 0:
            return None
        return min(100, round(obj.paid * 100 / obj.price))

    def get_deadline_status(self, obj):
        return obj.deadline_status()

    def get_totals(self, obj):
        agg = {'received': Decimal('0'), 'fund20': Decimal('0'), 'fund5': Decimal('0'),
               'company': Decimal('0'), 'monthly': Decimal('0')}
        for p in obj.payments.all():
            agg['received'] += p.amount
            agg['fund20'] += p.fund20_amount
            agg['fund5'] += p.fund5_amount
            agg['company'] += p.company_amount
            if p.kind == PaymentKind.MONTHLY:
                agg['monthly'] += p.amount
        agg['worker'] = obj.worker_paid
        return agg


class WorkerProjectSerializer(ProjectSerializer):
    """Проект глазами рабочего: без денег клиента и компании, только его сумма и выплаты."""

    class Meta(ProjectSerializer.Meta):
        fields = ['id', 'name', 'description', 'worker', 'worker_name', 'reviewer', 'reviewer_name',
                  'review_status', 'review_status_display', 'comments',
                  'client_name', 'client_phone', 'worker_amount', 'worker_paid', 'worker_debt', 'payouts',
                  'has_monthly', 'start_date', 'deadline_date', 'beta_date', 'finished_date', 'deadline_status',
                  'status', 'status_display', 'servers', 'created_at']

    def to_representation(self, instance):
        data = super().to_representation(instance)
        for server in data.get('servers', []):  # пароли и деньги серверов — только админу
            for key in ('password', 'amount', 'paid_from', 'paid_from_display', 'renewals'):
                server.pop(key, None)
        return data


class TesterProjectSerializer(ProjectSerializer):
    """Проект глазами тестировщика: без денег и серверов."""

    class Meta(ProjectSerializer.Meta):
        fields = ['id', 'name', 'description', 'worker', 'worker_name', 'worker_username', 'reviewer', 'reviewer_name',
                  'review_status', 'review_status_display', 'comments',
                  'start_date', 'deadline_date', 'beta_date', 'finished_date', 'deadline_status',
                  'status', 'status_display', 'created_at']


def project_serializer_for(user, project):
    """Как показать проект человеку: админ — целиком, свой проект — как рабочему,
    чужой (для тестировщика) — без денег."""
    if user.is_admin:
        return ProjectSerializer
    if project.worker_id == user.id:
        return WorkerProjectSerializer
    return TesterProjectSerializer


def serialize_projects(user, projects):
    return [project_serializer_for(user, p)(p).data for p in projects]


class ProjectCreateSerializer(ProjectSerializer):
    """Создание проекта: можно сразу записать предоплату клиента и купленный сервер."""
    prepayment = serializers.DecimalField(max_digits=14, decimal_places=2, write_only=True, required=False,
                                          allow_null=True, min_value=Decimal('0'), label='Предоплата')
    prepayment_date = serializers.DateField(write_only=True, required=False, allow_null=True,
                                            validators=[validate_not_future], label='Дата предоплаты')
    # сервер
    has_server = serializers.BooleanField(write_only=True, required=False, default=False)
    server_label = serializers.CharField(write_only=True, required=False, allow_blank=True)
    server_login = serializers.CharField(write_only=True, required=False, allow_blank=True)
    server_password = serializers.CharField(write_only=True, required=False, allow_blank=True)
    server_months = serializers.IntegerField(write_only=True, required=False, allow_null=True,
                                             min_value=1, max_value=60, label='Срок сервера (месяцев)')
    server_days = serializers.IntegerField(write_only=True, required=False, allow_null=True, min_value=1)
    server_amount = serializers.DecimalField(
        max_digits=14, decimal_places=2, write_only=True, required=False, allow_null=True)
    server_paid_by = serializers.ChoiceField(
        choices=Payer.choices, write_only=True, required=False, default=Payer.COMPANY, label='Кто платит за сервер')
    server_paid_from = serializers.ChoiceField(
        choices=Bucket.choices, write_only=True, required=False, allow_blank=True)
    server_purchase_date = serializers.DateField(write_only=True, required=False, allow_null=True,
                                                 label='Дата покупки сервера')

    class Meta(ProjectSerializer.Meta):
        fields = ProjectSerializer.Meta.fields + [
            'prepayment', 'prepayment_date',
            'has_server', 'server_label', 'server_login', 'server_password', 'server_months',
            'server_days', 'server_amount', 'server_paid_by', 'server_paid_from', 'server_purchase_date']

    def validate(self, attrs):
        attrs = super().validate(attrs)
        price = attrs.get('price') or Decimal('0')
        if price <= 0 and not attrs.get('has_monthly'):
            raise field_error('price', 'Укажите цену проекта.')
        prepayment = attrs.get('prepayment') or Decimal('0')
        if prepayment > price:
            raise field_error('prepayment', 'Предоплата не может быть больше цены проекта.')
        if attrs.get('has_monthly') and not attrs.get('monthly_amount'):
            raise field_error('monthly_amount', 'Укажите сумму ежемесячной оплаты.')
        if attrs.get('has_server'):
            validate_term(attrs, 'server_months', 'server_days', 'server_months')
            amount = attrs.get('server_amount') or Decimal('0')
            if amount < 0:
                raise field_error('server_amount', 'Стоимость сервера не может быть отрицательной.')
            if attrs.get('server_paid_by', Payer.COMPANY) == Payer.COMPANY:
                bucket = attrs.get('server_paid_from') or Bucket.COMPANY
                # сервер можно оплатить и из предоплаты, которая придёт вместе с проектом
                share = prepayment_share(prepayment, bucket, attrs.get('fund1_rate'), attrs.get('fund2_rate'))
                check_balance(bucket, amount, refund=share, field='server_amount')
        return attrs

    def create(self, validated_data):
        user = self.context['request'].user
        prepayment = validated_data.pop('prepayment', None)
        prepayment_date = validated_data.pop('prepayment_date', None)
        has_server = validated_data.pop('has_server', False)
        server_fields = {
            'label': validated_data.pop('server_label', ''),
            'login': validated_data.pop('server_login', ''),
            'password': validated_data.pop('server_password', ''),
            'months': validated_data.pop('server_months', None),
            'days': validated_data.pop('server_days', None),
            'paid_by': validated_data.pop('server_paid_by', Payer.COMPANY),
            'amount': validated_data.pop('server_amount', None) or Decimal('0'),
            'paid_from': validated_data.pop('server_paid_from', '') or Bucket.COMPANY,
            'purchase_date': validated_data.pop('server_purchase_date', None),
        }

        with transaction.atomic():
            project = Project.objects.create(**validated_data)
            link_project_client(project, user)
            if prepayment:
                Payment.objects.create(project=project, kind=PaymentKind.PAYMENT, amount=prepayment,
                                       date=prepayment_date or timezone.localdate(),
                                       note='Предоплата', created_by=user)
            if has_server and (server_fields['months'] or server_fields['days']):
                purchase = server_fields['purchase_date'] or timezone.localdate()
                end = term_end(purchase, server_fields['months'], server_fields['days'])
                Server.objects.create(
                    project=project,
                    label=server_fields['label'] or f'Сервер: {project.name}',
                    login=server_fields['login'],
                    password=server_fields['password'],
                    purchase_date=purchase,
                    months=server_fields['months'],
                    days=(end - purchase).days,
                    expiry_date=end,
                    amount=server_fields['amount'],
                    paid_by=server_fields['paid_by'],
                    paid_from=server_fields['paid_from'],
                )
        return project

    def to_representation(self, instance):
        return ProjectSerializer(instance, context=self.context).data


def prepayment_share(amount, bucket, rate1=None, rate2=None) -> Decimal:
    """Сколько из предоплаты попадёт в корзину (по ставкам проекта или общим)."""
    if not amount:
        return Decimal('0')
    settings = GlobalSettings.load()
    rate1 = settings.fund1_rate if rate1 is None else rate1
    rate2 = settings.fund2_rate if rate2 is None else rate2
    f1 = money(amount * rate1 / Decimal('100'))
    f2 = money(amount * rate2 / Decimal('100'))
    return {Bucket.FUND20: f1, Bucket.FUND5: f2, Bucket.COMPANY: amount - f1 - f2}[bucket]


class NotificationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Notification
        fields = ['id', 'kind', 'title', 'message', 'is_read', 'created_at']


class GlobalSettingsSerializer(serializers.ModelSerializer):
    class Meta:
        model = GlobalSettings
        fields = ['fund1_rate', 'fund1_name', 'fund2_rate', 'fund2_name']

    def validate(self, attrs):
        r1 = attrs.get('fund1_rate', self.instance.fund1_rate if self.instance else 0)
        r2 = attrs.get('fund2_rate', self.instance.fund2_rate if self.instance else 0)
        if r1 + r2 > 100:
            raise field_error('fund2_rate', f'Сумма ставок фондов не может превышать 100% (сейчас {r1 + r2}%).')
        return attrs


# --------------------------------------------------------------------------- #
#  Задачи
# --------------------------------------------------------------------------- #
class SubTaskSerializer(serializers.ModelSerializer):
    class Meta:
        model = SubTask
        fields = ['id', 'task', 'title', 'is_done', 'position', 'done_at']
        read_only_fields = ['done_at']

    def validate_title(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError('Введите название подзадачи.')
        return value

    def validate_task(self, task):
        user = self.context['request'].user
        if not user.is_admin and task.assignee_id != user.id:
            raise serializers.ValidationError('Нет доступа к этой задаче.')
        return task


class TaskSerializer(serializers.ModelSerializer):
    assignee_name = serializers.SerializerMethodField()
    created_by_name = serializers.SerializerMethodField()
    project_name = serializers.CharField(source='project.name', read_only=True, default=None)
    status_display = serializers.CharField(source='get_status_display', read_only=True)
    priority_display = serializers.CharField(source='get_priority_display', read_only=True)
    deadline_state = serializers.SerializerMethodField()
    subtasks = SubTaskSerializer(many=True, read_only=True)
    subtasks_total = serializers.SerializerMethodField()
    subtasks_done = serializers.SerializerMethodField()

    class Meta:
        model = Task
        fields = ['id', 'title', 'description', 'assignee', 'assignee_name', 'created_by', 'created_by_name',
                  'project', 'project_name', 'status', 'status_display', 'priority', 'priority_display',
                  'deadline', 'deadline_state', 'position', 'completed_at',
                  'from_site', 'client_name', 'client_phone',
                  'subtasks', 'subtasks_total', 'subtasks_done', 'created_at', 'updated_at']
        read_only_fields = ['created_by', 'completed_at', 'position', 'from_site', 'client_name', 'client_phone']
        extra_kwargs = {'assignee': {'required': False}}

    def get_assignee_name(self, obj):
        return str(obj.assignee)

    def get_created_by_name(self, obj):
        return str(obj.created_by) if obj.created_by else None

    def get_deadline_state(self, obj):
        return obj.deadline_state()

    def get_subtasks_total(self, obj):
        return len(obj.subtasks.all())

    def get_subtasks_done(self, obj):
        return sum(1 for st in obj.subtasks.all() if st.is_done)

    def validate_title(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError('Введите название задачи.')
        return value

    def validate(self, attrs):
        user = self.context['request'].user
        if not user.is_admin:
            # рабочий ведёт только свои задачи и только по своим проектам
            assignee = attrs.get('assignee')
            if assignee and assignee.id != user.id:
                raise field_error('assignee', 'Рабочий может назначать задачи только себе.')
            project = attrs.get('project')
            if project and project.worker_id != user.id:
                raise field_error('project', 'Можно привязать задачу только к своему проекту.')
        elif not self.instance and not attrs.get('assignee'):
            raise field_error('assignee', 'Выберите исполнителя.')
        return attrs

    def create(self, validated_data):
        user = self.context['request'].user
        validated_data.setdefault('assignee', user)
        validated_data['created_by'] = user
        # новая задача — в конец колонки
        last = Task.objects.filter(status=validated_data.get('status', TaskStatus.TODO)).order_by('-position').first()
        validated_data['position'] = (last.position + 1) if last else 0
        return super().create(validated_data)


# --------------------------------------------------------------------------- #
#  Личный план
# --------------------------------------------------------------------------- #
class PlanItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = PlanItem
        fields = ['id', 'period', 'date', 'title', 'is_done', 'done_at', 'carried', 'position', 'created_at']
        read_only_fields = ['done_at', 'carried', 'position', 'created_at']

    def validate_title(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError('Напишите, что нужно сделать.')
        return value

    def validate(self, attrs):
        if self.instance and ('period' in attrs or 'date' in attrs):
            # перенос делается через «Перенести невыполненные» — так сохраняется история
            if attrs.get('period', self.instance.period) != self.instance.period or \
                    attrs.get('date', self.instance.date) != self.instance.date:
                raise field_error('date', 'Пункт плана нельзя переставить на другую дату — перенесите невыполненные.')
        return attrs


class CarryOverSerializer(serializers.Serializer):
    period = serializers.ChoiceField(choices=PlanItem._meta.get_field('period').choices, label='Период')
    from_date = serializers.DateField(label='Откуда')
    to_date = serializers.DateField(label='Куда')

    def validate(self, attrs):
        from .models import PlanPeriod, week_start
        if attrs['period'] == PlanPeriod.WEEK:
            attrs['from_date'], attrs['to_date'] = week_start(attrs['from_date']), week_start(attrs['to_date'])
        if attrs['to_date'] <= attrs['from_date']:
            raise field_error('to_date', 'Переносить можно только вперёд — на более позднюю дату.')
        return attrs


# --------------------------------------------------------------------------- #
#  Расходы
# --------------------------------------------------------------------------- #
class ExpenseSerializer(serializers.ModelSerializer):
    category_display = serializers.CharField(source='get_category_display', read_only=True)
    paid_from_display = serializers.CharField(source='get_paid_from_display', read_only=True)
    project_name = serializers.CharField(source='project.name', read_only=True, default=None)
    created_by_name = serializers.SerializerMethodField()

    class Meta:
        model = Expense
        fields = ['id', 'date', 'amount', 'category', 'category_display', 'title', 'note',
                  'paid_from', 'paid_from_display', 'project', 'project_name', 'created_by_name', 'created_at']
        extra_kwargs = {'amount': {'min_value': Decimal('0.01')}, 'date': {'validators': [validate_not_future]}}

    def get_created_by_name(self, obj):
        return str(obj.created_by) if obj.created_by_id else None

    def validate_title(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError('Напишите, на что потрачено.')
        return value

    def validate(self, attrs):
        inst = self.instance
        bucket = attrs.get('paid_from', inst.paid_from if inst else Bucket.COMPANY)
        amount = attrs.get('amount', inst.amount if inst else Decimal('0'))
        refund = inst.amount if inst and inst.paid_from == bucket else Decimal('0')
        if not inst or 'amount' in attrs or 'paid_from' in attrs:
            check_balance(bucket, amount, refund)
        return attrs


# --------------------------------------------------------------------------- #
#  Публичный сайт: рабочие и заявки клиентов (без входа)
# --------------------------------------------------------------------------- #
def public_workers():
    """Рабочие, которых видно на сайте: активные, с ФИО и не скрытые админом."""
    return (User.with_role(User.Role.WORKER)
            .filter(is_active=True, show_on_site=True).exclude(full_name='')
            .order_by('full_name'))


class PublicWorkerSerializer(serializers.ModelSerializer):
    """Публичная карточка рабочего. Только то, что можно показать всем:
    без логина, телефона, денег и ролей."""
    projects_done = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = ['id', 'full_name', 'specialty', 'about', 'projects_done']

    def get_projects_done(self, obj):
        return obj.projects.filter(status=ProjectStatus.DONE).count()


def public_projects():
    """Проекты, которые видно на сайте: активные и не скрытые админом."""
    return Project.objects.filter(status=ProjectStatus.ACTIVE, show_on_site=True).order_by('name')


class PublicProjectSerializer(serializers.ModelSerializer):
    """Проект на сайте — только название. Деньги, клиент, сроки и описание не показываются.
    `worker` — исполнитель проекта, если он есть на сайте: его подставляем по умолчанию."""
    worker = serializers.SerializerMethodField()

    class Meta:
        model = Project
        fields = ['id', 'name', 'worker']

    def get_worker(self, obj):
        w = obj.worker
        return w.id if w.is_active and w.show_on_site and w.full_name else None


class PublicTaskListSerializer(serializers.ModelSerializer):
    """Задача с сайта в публичном списке: что, где, у кого и в каком статусе.
    Имя и телефон заказчика (из проекта) наружу не отдаются."""
    project_name = serializers.CharField(source='project.name', read_only=True, default=None)
    assignee_name = serializers.SerializerMethodField()
    status_display = serializers.CharField(source='get_status_display', read_only=True)

    class Meta:
        model = Task
        fields = ['id', 'title', 'description', 'project', 'project_name', 'assignee', 'assignee_name',
                  'status', 'status_display', 'priority', 'deadline', 'created_at', 'completed_at']

    def get_assignee_name(self, obj):
        return obj.assignee.full_name or 'Рабочий'


MAX_DEADLINE_DAYS = 3 * 365


class PublicTaskSerializer(serializers.ModelSerializer):
    """Задача от заказчика с сайта: сразу попадает рабочему в «К выполнению».
    Имя и телефон заказчика не спрашиваем — они уже есть в проекте.
    `website` — ловушка для ботов: человек его не видит и не заполняет."""
    website = serializers.CharField(required=False, allow_blank=True, write_only=True)
    project = serializers.PrimaryKeyRelatedField(queryset=Project.objects.none(), label='Проект')
    assignee = serializers.PrimaryKeyRelatedField(queryset=User.objects.none(), label='Рабочий')
    priority = serializers.ChoiceField(choices=[TaskPriority.MEDIUM, TaskPriority.HIGH], required=False,
                                       default=TaskPriority.MEDIUM)

    class Meta:
        model = Task
        fields = ['id', 'project', 'assignee', 'title', 'description', 'deadline', 'priority', 'website']
        read_only_fields = ['id']
        extra_kwargs = {
            'title': {'max_length': 200},
            'description': {'required': False, 'allow_blank': True, 'max_length': 3000},
            'deadline': {'required': False, 'allow_null': True},
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['project'].queryset = public_projects()
        self.fields['assignee'].queryset = public_workers()

    def validate_title(self, value):
        value = value.strip()
        if len(value) < 3:
            raise serializers.ValidationError('Коротко напишите, что нужно сделать.')
        return value

    def validate_deadline(self, value):
        if value is None:
            return value
        today = timezone.localdate()
        if value < today:
            raise serializers.ValidationError('Дедлайн не может быть в прошлом.')
        if value > today + timedelta(days=MAX_DEADLINE_DAYS):
            raise serializers.ValidationError('Дедлайн слишком далеко — не больше трёх лет.')
        return value

    def create(self, validated_data):
        validated_data.pop('website', None)
        validated_data['description'] = validated_data.get('description', '').strip()
        validated_data['status'] = TaskStatus.TODO
        project = validated_data['project']
        validated_data.update(from_site=True, client_name=project.client_name, client_phone=project.client_phone)
        # в конец колонки «К выполнению», как и обычная новая задача
        last = Task.objects.filter(status=TaskStatus.TODO).order_by('-position').first()
        validated_data['position'] = (last.position + 1) if last else 0
        return super().create(validated_data)


# --------------------------------------------------------------------------- #
#  CRM: клиенты
# --------------------------------------------------------------------------- #
def link_project_client(project, user=None):
    """Связать проект с карточкой клиента в CRM.

    Выбран клиент из CRM — имя и телефон проекта берутся из карточки.
    Клиент указан только текстом — ищем карточку с тем же именем (и телефоном), иначе создаём
    новую со статусом «Клиент (договор)»: раз есть проект, договор уже заключён.
    """
    if project.client_id:
        c = project.client
        changed = project.client_name != c.name or (c.phone and project.client_phone != c.phone)
        if changed:
            project.client_name, project.client_phone = c.name, c.phone or project.client_phone
            project.save(update_fields=['client_name', 'client_phone'])
        return
    name = (project.client_name or '').strip()
    if not name:
        return
    phone = (project.client_phone or '').strip()
    client = find_client(name, phone)
    if client is None:
        client = Client.objects.create(name=name, phone=phone, status=ClientStatus.WON, created_by=user)
        ClientActivity.objects.create(client=client, kind=ClientActivity.Kind.CREATED, author=user,
                                      new_status=ClientStatus.WON, text=f'Создан по проекту «{project.name}»')
    project.client = client
    project.save(update_fields=['client'])


def find_client(name, phone=''):
    """Карточка клиента по имени (без учёта регистра, и для кириллицы тоже) и, если есть, телефону.

    Сравниваем в Python: SQLite не умеет регистронезависимо сравнивать кириллицу.
    """
    key = name.strip().casefold()
    same = [c for c in Client.objects.only('id', 'name', 'phone') if c.name.strip().casefold() == key]
    return next((c for c in same if phone and c.phone == phone), None) or (same[0] if same else None)


class ClientActivitySerializer(serializers.ModelSerializer):
    kind_display = serializers.CharField(source='get_kind_display', read_only=True)
    author_name = serializers.SerializerMethodField()
    old_status_display = serializers.CharField(source='get_old_status_display', read_only=True)
    new_status_display = serializers.CharField(source='get_new_status_display', read_only=True)

    class Meta:
        model = ClientActivity
        fields = ['id', 'kind', 'kind_display', 'text', 'old_status', 'old_status_display',
                  'new_status', 'new_status_display', 'author', 'author_name', 'created_at']
        read_only_fields = ['old_status', 'new_status', 'author', 'created_at']

    def get_author_name(self, obj):
        return str(obj.author) if obj.author_id else None

    def validate_kind(self, kind):
        if kind in (ClientActivity.Kind.STATUS, ClientActivity.Kind.CREATED):
            raise serializers.ValidationError('Эти записи создаются автоматически.')
        return kind

    def validate_text(self, text):
        text = text.strip()
        if not text:
            raise serializers.ValidationError('Напишите текст записи.')
        return text


class ClientProjectSerializer(serializers.ModelSerializer):
    status_display = serializers.CharField(source='get_status_display', read_only=True)
    paid = serializers.DecimalField(max_digits=14, decimal_places=2, read_only=True)
    debt = serializers.DecimalField(max_digits=14, decimal_places=2, read_only=True)

    class Meta:
        model = Project
        fields = ['id', 'name', 'status', 'status_display', 'price', 'paid', 'debt', 'deadline_date']


class ClientSerializer(serializers.ModelSerializer):
    """Клиент в CRM. Смена статуса сама записывается в историю."""
    status_display = serializers.CharField(source='get_status_display', read_only=True)
    source_display = serializers.CharField(source='get_source_display', read_only=True)
    responsible_name = serializers.SerializerMethodField()
    projects_count = serializers.SerializerMethodField()
    contact_state = serializers.SerializerMethodField()

    class Meta:
        model = Client
        fields = ['id', 'name', 'contact_person', 'phone', 'email', 'messenger', 'source', 'source_display',
                  'status', 'status_display', 'responsible', 'responsible_name', 'budget', 'next_contact',
                  'contact_state', 'lost_reason', 'note', 'position', 'projects_count',
                  'created_at', 'updated_at', 'status_changed_at']
        read_only_fields = ['position', 'created_at', 'updated_at', 'status_changed_at']
        extra_kwargs = {'budget': {'min_value': Decimal('0')}}

    def get_responsible_name(self, obj):
        return str(obj.responsible) if obj.responsible_id else None

    def get_projects_count(self, obj):
        return len(obj.projects.all())

    def get_contact_state(self, obj):
        """Пора связаться: overdue — просрочено, today — сегодня, soon — в ближайшие 2 дня."""
        if not obj.next_contact or obj.status in (ClientStatus.WON, ClientStatus.LOST):
            return None
        left = (obj.next_contact - timezone.localdate()).days
        return 'overdue' if left < 0 else 'today' if left == 0 else 'soon' if left <= 2 else None

    def validate_name(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError('Укажите имя клиента или название компании.')
        return value

    def validate(self, attrs):
        status = attrs.get('status', self.instance.status if self.instance else ClientStatus.NEW)
        reason = attrs.get('lost_reason', self.instance.lost_reason if self.instance else '')
        if status == ClientStatus.LOST and not (reason or '').strip():
            raise field_error('lost_reason', 'Укажите причину отказа.')
        return attrs

    def _author(self):
        request = self.context.get('request')
        return request.user if request and request.user.is_authenticated else None

    def create(self, validated_data):
        last = Client.objects.filter(status=validated_data.get('status', ClientStatus.NEW)).order_by('-position').first()
        validated_data['position'] = (last.position + 1) if last else 0
        validated_data['created_by'] = self._author()
        client = super().create(validated_data)
        ClientActivity.objects.create(client=client, kind=ClientActivity.Kind.CREATED, author=self._author(),
                                      new_status=client.status, text='Клиент добавлен в CRM')
        return client

    def update(self, instance, validated_data):
        old = instance.status
        new = validated_data.get('status', old)
        if new != old:
            validated_data['status_changed_at'] = timezone.now()
        client = super().update(instance, validated_data)
        if new != old:
            record_status_change(client, old, new, self._author())
        return client


def record_status_change(client, old, new, author, text=''):
    ClientActivity.objects.create(
        client=client, kind=ClientActivity.Kind.STATUS, author=author, old_status=old, new_status=new,
        text=text or (client.lost_reason if new == ClientStatus.LOST else ''))


class ClientDetailSerializer(ClientSerializer):
    activities = ClientActivitySerializer(many=True, read_only=True)
    projects = ClientProjectSerializer(many=True, read_only=True)

    class Meta(ClientSerializer.Meta):
        fields = ClientSerializer.Meta.fields + ['activities', 'projects']


# --------------------------------------------------------------------------- #
#  API-ключи
# --------------------------------------------------------------------------- #
class ApiKeySerializer(serializers.ModelSerializer):
    user_name = serializers.SerializerMethodField()
    active = serializers.SerializerMethodField()

    class Meta:
        model = ApiKey
        fields = ['id', 'name', 'prefix', 'read_only', 'user', 'user_name', 'active',
                  'created_at', 'last_used_at', 'revoked_at']
        read_only_fields = ['prefix', 'user', 'created_at', 'last_used_at', 'revoked_at']

    def get_user_name(self, obj):
        return str(obj.user)

    def get_active(self, obj):
        return obj.revoked_at is None

    def validate_name(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError('Назовите ключ, например «ChatGPT».')
        return value
