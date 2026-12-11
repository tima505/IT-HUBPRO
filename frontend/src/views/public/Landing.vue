<template>
  <div class="landing">
    <!-- Живой фон: мягкие градиентные пятна -->
    <div class="bg" aria-hidden="true">
      <span class="blob b1"></span>
      <span class="blob b2"></span>
      <span class="blob b3"></span>
    </div>

    <!-- ===== Шапка ===== -->
    <header class="lnav" :class="{ scrolled }">
      <div class="wrap lnav-in">
        <button class="brand" @click="scrollTo('top')">
          <span class="logo"><Icon name="code" :size="20" :stroke-width="2.2" /></span>
          <span class="brand-name">IT Hub<span class="grad-text">Pro</span></span>
        </button>

        <nav class="links">
          <button @click="scrollTo('how')">Как это работает</button>
          <button @click="scrollTo('task')">Добавить задачу</button>
        </nav>

        <div class="row gap-8">
          <button class="btn ghost icon-btn" @click="toggleTheme" :title="theme === 'dark' ? 'Светлая тема' : 'Тёмная тема'">
            <Icon :name="theme === 'dark' ? 'sun' : 'moon'" :size="18" />
          </button>
          <router-link v-if="auth.isAuthenticated" to="/cabinet" class="btn primary login-btn">
            <Icon name="dashboard" :size="17" /> Кабинет
          </router-link>
          <router-link v-else to="/login" class="btn primary login-btn">
            Войти <Icon name="arrow-right" :size="17" />
          </router-link>
        </div>
      </div>
    </header>

    <!-- ===== Первый экран ===== -->
    <section ref="top" class="hero wrap">
      <div class="hero-text">
        <div class="pill animate-in"><span class="pill-dot"></span> Для наших заказчиков — без регистрации</div>
        <h1 class="hero-title animate-in d1">
          Поставьте задачу<br />
          по своему проекту <span class="grad-anim">за минуту</span>
        </h1>
        <p class="hero-sub animate-in d2">
          Выберите свой проект, опишите, что нужно сделать, и выберите рабочего —
          задача сразу появится у него в работе.
        </p>
        <div class="hero-cta animate-in d3">
          <button class="btn primary big" @click="scrollTo('task')">
            Добавить задачу <Icon name="arrow-right" :size="18" />
          </button>
          <button class="btn big" @click="scrollTo('how')">
            <Icon name="info" :size="18" /> Как это работает
          </button>
        </div>

        <div class="stats animate-in d4">
          <div class="stat">
            <b class="mono">{{ shownProjects }}</b>
            <span>{{ plural(projects.length, 'проект в работе', 'проекта в работе', 'проектов в работе') }}</span>
          </div>
          <div class="stat-sep"></div>
          <div class="stat">
            <b class="mono">{{ shownWorkers }}</b>
            <span>{{ plural(workers.length, 'специалист', 'специалиста', 'специалистов') }}</span>
          </div>
          <div class="stat-sep"></div>
          <div class="stat">
            <b class="mono">0</b>
            <span>регистраций</span>
          </div>
        </div>
      </div>

      <!-- Витрина: «живая» карточка задачи -->
      <div class="hero-visual animate-in d3" aria-hidden="true">
        <div class="glass main-card">
          <div class="row between">
            <span class="eyebrow">Новая задача</span>
            <span class="badge amber"><Icon name="zap" :size="12" /> срочно</span>
          </div>
          <div class="mock-project"><Icon name="folder" :size="14" /> {{ projects[0]?.name || 'Ваш проект' }}</div>
          <div class="mock-title">Поменять баннер на главной</div>
          <div class="mock-line w90"></div>
          <div class="mock-line w70"></div>
          <div class="mock-row">
            <span class="mock-chip"><Icon name="calendar" :size="14" /> через 5 дней</span>
            <span class="mock-chip"><Icon name="kanban" :size="14" /> К выполнению</span>
          </div>
          <div class="mock-team">
            <span v-for="(w, i) in heroAvatars" :key="i" class="m-av" :style="{ background: w.grad }">{{ w.ini }}</span>
            <span class="muted small">выберите рабочего</span>
          </div>
          <div class="mock-progress"><span></span></div>
        </div>
        <div class="glass float-card fc1">
          <span class="fc-ico ok"><Icon name="check" :size="16" :stroke-width="2.6" /></span>
          <div><b>Задача у рабочего</b><div class="muted small">сразу в работе</div></div>
        </div>
        <div class="glass float-card fc2">
          <span class="fc-ico info"><Icon name="bell" :size="16" /></span>
          <div><b>Уведомление</b><div class="muted small">рабочий узнает сразу</div></div>
        </div>
      </div>

      <button class="scroll-hint" @click="scrollTo('how')" aria-label="Прокрутить вниз">
        <Icon name="chevron-down" :size="20" />
      </button>
    </section>

    <!-- ===== Как это работает ===== -->
    <section ref="how" class="section wrap">
      <div class="sec-head" v-reveal>
        <div class="eyebrow">Как это работает</div>
        <h2 class="sec-title">Три шага — и задача в работе</h2>
      </div>
      <div class="steps">
        <div v-for="(s, i) in steps" :key="s.title" class="step" v-reveal="i">
          <span class="step-num">{{ i + 1 }}</span>
          <span class="step-ico"><Icon :name="s.icon" :size="22" /></span>
          <h3>{{ s.title }}</h3>
          <p class="muted">{{ s.text }}</p>
        </div>
      </div>
    </section>

    <!-- ===== Новая задача: выбрать проект, описать, выбрать рабочего ===== -->
    <section ref="taskSec" class="section wrap last">
      <div class="task-grid">
        <div class="task-info" v-reveal>
          <div class="eyebrow">Новая задача</div>
          <h2 class="sec-title">Добавьте задачу</h2>
          <p class="muted sec-sub">Выберите свой проект, напишите, что нужно сделать, и кому отправить. Регистрироваться не нужно.</p>
          <ul class="perks">
            <li><span><Icon name="kanban" :size="16" /></span> Задача сразу появится у рабочего в работе</li>
            <li><span><Icon name="bell" :size="16" /></span> Рабочий получит уведомление</li>
            <li><span><Icon name="shield" :size="16" /></span> Ваш номер видит только наша команда</li>
          </ul>
        </div>

        <div class="form-card" v-reveal="1">
        <transition name="swap" mode="out-in">
          <!-- Успех -->
          <div v-if="sent" key="ok" class="success">
            <svg class="check-anim" viewBox="0 0 52 52" aria-hidden="true">
              <circle cx="26" cy="26" r="24" />
              <path d="M15 27 l7 7 l15 -15" />
            </svg>
            <h3>Задача отправлена!</h3>
            <p class="muted">
              «{{ sent.title }}» уже у <b>{{ sent.worker }}</b> в списке «К выполнению».
              Рабочий получил уведомление.
            </p>
            <div class="row gap-8 wrap center">
              <button class="btn" @click="again"><Icon name="plus" :size="16" /> Добавить ещё задачу</button>
              <button class="btn primary" @click="scrollTo('top')">Наверх</button>
            </div>
          </div>

          <!-- Форма -->
          <form v-else key="form" class="tform" novalidate @submit.prevent="submit">
            <div class="field" :class="{ bad: shownError('project') }">
              <label>Ваш проект *</label>
              <div v-if="projects.length > 6" class="search">
                <Icon name="search" :size="16" class="s-ico" />
                <input v-model="q" class="input s-input" placeholder="Найти проект по названию…" />
                <button v-if="q" type="button" class="s-clear" @click="q = ''" aria-label="Очистить"><Icon name="close" :size="13" /></button>
              </div>
              <div v-if="loading" class="ppick"><span v-for="i in 3" :key="i" class="sk sk-opt"></span></div>
              <div v-else-if="loadError" class="alert"><Icon name="alert" :size="17" /> Не удалось загрузить проекты.
                <button type="button" class="btn sm" @click="load">Ещё раз</button></div>
              <div v-else-if="!projects.length" class="muted small">Сейчас нет открытых проектов.</div>
              <div v-else class="ppick">
                <button v-for="p in shownList" :key="p.id" type="button" class="wopt" :class="{ on: form.project === p.id }" @click="pickProject(p)">
                  <span class="w-av" :style="{ background: gradFor(p.id) }">{{ initials(p.name) }}</span>
                  <span class="w-txt"><b>{{ p.name }}</b><small>{{ workerOf(p)?.full_name || 'команда IT HubPro' }}</small></span>
                </button>
                <div v-if="q && !shownList.length" class="muted small">Проект «{{ q }}» не найден.</div>
              </div>
              <small v-if="shownError('project')" class="err">{{ shownError('project') }}</small>
            </div>

            <div class="field" :class="{ bad: shownError('title') }">
              <label for="t-title">Что нужно сделать *</label>
              <input id="t-title" v-model="form.title" class="input" placeholder="Например: поменять баннер на главной" maxlength="200" />
              <small v-if="shownError('title')" class="err">{{ shownError('title') }}</small>
            </div>

            <div class="field">
              <label for="t-desc" class="row between">
                <span>Подробности</span>
                <span class="counter" :class="{ warn: form.description.length > 2800 }">{{ form.description.length }} / 3000</span>
              </label>
              <textarea id="t-desc" v-model="form.description" class="input" rows="3" maxlength="3000"
                placeholder="Где, что именно и как должно быть. Можно вставить ссылки."></textarea>
            </div>

            <div class="field" :class="{ bad: shownError('assignee') }">
              <label>Кому отправить *</label>
              <div class="wpick">
                <button v-for="w in workers" :key="w.id" type="button" class="wopt" :class="{ on: form.assignee === w.id }" @click="form.assignee = w.id">
                  <span class="w-av" :style="{ background: gradFor(w.id) }">{{ initials(w.full_name) }}</span>
                  <span class="w-txt">
                    <b>{{ w.full_name }}</b>
                    <small>{{ current && w.id === current.worker ? 'ведёт ваш проект' : (w.specialty || 'Разработчик') }}</small>
                  </span>
                </button>
              </div>
              <small v-if="shownError('assignee')" class="err">{{ shownError('assignee') }}</small>
            </div>

            <div class="grid-2">
              <div class="field" :class="{ bad: shownError('deadline') }">
                <label for="t-deadline">Срок</label>
                <input id="t-deadline" v-model="form.deadline" class="input" type="date" :min="today" :max="maxDate" />
                <div class="presets">
                  <button v-for="p in presets" :key="p.label" type="button" class="chip" :class="{ on: form.deadline === (p.days === null ? '' : addDays(p.days)) }"
                    @click="form.deadline = p.days === null ? '' : addDays(p.days)">{{ p.label }}</button>
                </div>
                <small v-if="shownError('deadline')" class="err">{{ shownError('deadline') }}</small>
              </div>
              <div class="field">
                <label>Срочность</label>
                <button type="button" class="urgent" :class="{ on: form.priority === 'high' }" @click="form.priority = form.priority === 'high' ? 'medium' : 'high'">
                  <span class="u-ico"><Icon name="zap" :size="17" /></span>
                  <span class="w-txt"><b>Срочно</b><small>{{ form.priority === 'high' ? 'высокий приоритет' : 'нажмите, если горит' }}</small></span>
                  <span class="u-switch"><span></span></span>
                </button>
              </div>
            </div>

            <div class="divider"><span>Ваши контакты</span></div>
            <div class="grid-2">
              <div class="field" :class="{ bad: shownError('client_name') }">
                <label for="t-name">Ваше имя *</label>
                <input id="t-name" v-model="form.client_name" class="input" placeholder="Как к вам обращаться" maxlength="100" autocomplete="name" />
                <small v-if="shownError('client_name')" class="err">{{ shownError('client_name') }}</small>
              </div>
              <div class="field" :class="{ bad: shownError('client_phone') }">
                <label for="t-phone">Телефон</label>
                <input id="t-phone" v-model="form.client_phone" class="input" type="tel" inputmode="tel" placeholder="+7 700 000 00 00" maxlength="30" autocomplete="tel" />
                <small v-if="shownError('client_phone')" class="err">{{ shownError('client_phone') }}</small>
              </div>
            </div>

            <!-- ловушка для ботов: человек это поле не видит -->
            <input v-model="form.website" class="hp" type="text" name="website" tabindex="-1" autocomplete="off" aria-hidden="true" />

            <transition name="pop">
              <div v-if="serverError" class="alert" role="alert"><Icon name="alert" :size="17" /> {{ serverError }}</div>
            </transition>

            <button class="btn primary big block" :disabled="sending">
              <span v-if="sending" class="spinner"></span>
              <template v-else>Отправить задачу <Icon name="send" :size="17" /></template>
            </button>
          </form>
        </transition>
        </div>
      </div>
    </section>

    <footer class="lfoot">
      <div class="wrap row between wrap-m gap-12">
        <div class="row gap-8">
          <span class="logo sm"><Icon name="code" :size="15" :stroke-width="2.2" /></span>
          <b>IT Hub<span class="grad-text">Pro</span></b>
          <span class="muted small">© {{ year }}</span>
        </div>
        <div class="row gap-16 small">
          <button class="flink" @click="scrollTo('task')">Добавить задачу</button>
          <router-link :to="auth.isAuthenticated ? '/cabinet' : '/login'" class="flink">Вход для сотрудников</router-link>
        </div>
      </div>
    </footer>

  </div>
</template>

<script setup>
import { ref, reactive, computed, onMounted, onUnmounted } from 'vue'
import api from '../../api'
import { useAuth } from '../../stores/auth'
import { theme, toggleTheme } from '../../theme'
import Icon from '../../components/Icon.vue'

const auth = useAuth()
const year = new Date().getFullYear()

// ---------- Появление блоков при прокрутке ----------
let observer = null
const pending = []
const vReveal = {
  mounted(el, binding) {
    el.classList.add('reveal')
    if (typeof binding.value === 'number') el.style.transitionDelay = `${Math.min(binding.value, 8) * 70}ms`
    if (observer) observer.observe(el)
    else pending.push(el)
  },
  unmounted(el) { observer?.unobserve(el) },
}

// ---------- Шапка и навигация ----------
const scrolled = ref(false)
const top = ref(null), how = ref(null), taskSec = ref(null)
const sections = { top, how, task: taskSec }
function onScroll() { scrolled.value = window.scrollY > 12 }
function scrollTo(name) {
  if (name === 'top') return window.scrollTo({ top: 0, behavior: 'smooth' })
  const el = sections[name]?.value
  if (!el) return
  window.scrollTo({ top: el.getBoundingClientRect().top + window.scrollY - 76, behavior: 'smooth' })
}

// ---------- Данные ----------
const projects = ref([])
const workers = ref([])
const loading = ref(true)
const loadError = ref(false)
const q = ref('')

const GRADS = [
  'linear-gradient(135deg,#6366f1,#a855f7)', 'linear-gradient(135deg,#06b6d4,#6366f1)',
  'linear-gradient(135deg,#ec4899,#8b5cf6)', 'linear-gradient(135deg,#10b981,#0ea5e9)',
  'linear-gradient(135deg,#f59e0b,#ef4444)', 'linear-gradient(135deg,#8b5cf6,#22d3ee)',
]
const gradFor = (id) => GRADS[id % GRADS.length]
function initials(n) {
  const parts = String(n || '?').trim().split(/\s+/).filter(Boolean)
  return (parts.length > 1 ? parts[0][0] + parts[1][0] : parts[0].slice(0, 2)).toUpperCase()
}
const workerOf = (p) => workers.value.find(w => w.id === p.worker)
const heroAvatars = computed(() => {
  const list = workers.value.slice(0, 3).map(w => ({ ini: initials(w.full_name), grad: gradFor(w.id) }))
  return list.length ? list : [0, 1, 2].map(i => ({ ini: '', grad: GRADS[i] }))
})
const norm = (s) => String(s || '').toLowerCase().replace(/ё/g, 'е').trim()
const shownList = computed(() => projects.value.filter(p => norm(p.name).includes(norm(q.value))))

function plural(n, one, few, many) {
  const a = Math.abs(n) % 100, b = a % 10
  if (a > 10 && a < 20) return many
  if (b > 1 && b < 5) return few
  if (b === 1) return one
  return many
}

// плавный счётчик чисел в первом экране
const shownProjects = ref(0)
const shownWorkers = ref(0)
function countUp(target, out) {
  const start = performance.now(), dur = 900
  const tick = (t) => {
    const k = Math.min(1, (t - start) / dur)
    out.value = Math.round(target * (1 - Math.pow(1 - k, 3)))
    if (k < 1) requestAnimationFrame(tick)
  }
  requestAnimationFrame(tick)
}

async function load() {
  loading.value = true; loadError.value = false
  try {
    const { data } = await api.get('/public/site/')
    projects.value = data.projects
    workers.value = data.workers
    if (form.project && !data.projects.some(p => p.id === form.project)) form.project = null
    if (form.assignee && !data.workers.some(w => w.id === form.assignee)) form.assignee = null
    if (!form.project && data.projects.length === 1) pickProject(data.projects[0])
    countUp(data.projects.length, shownProjects)
    countUp(data.workers.length, shownWorkers)
  } catch {
    loadError.value = true
  } finally { loading.value = false }
}

const steps = [
  { icon: 'folder', title: 'Выберите свой проект', text: 'В форме ниже — найдите его по названию.' },
  { icon: 'edit', title: 'Опишите задачу', text: 'Что нужно сделать и, если важно, к какому сроку.' },
  { icon: 'send', title: 'Выберите рабочего', text: 'Задача сразу попадёт к нему в работу, а он получит уведомление.' },
]

// ---------- Окно задачи ----------
const pad = (n) => String(n).padStart(2, '0')
const iso = (d) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`
function addDays(days) { const d = new Date(); d.setDate(d.getDate() + days); return iso(d) }
const today = iso(new Date())
const maxDate = addDays(3 * 365)
const presets = [
  { label: 'Без срока', days: null }, { label: 'Завтра', days: 1 },
  { label: 'Неделя', days: 7 }, { label: 'Месяц', days: 30 },
]

// имя и телефон запоминаем в браузере — заказчику не нужно вводить их каждый раз
const CONTACT_KEY = 'public:contact'
function savedContact() {
  try { return JSON.parse(localStorage.getItem(CONTACT_KEY) || '{}') } catch { return {} }
}

const form = reactive({ project: null, title: '', description: '', assignee: null, deadline: '', priority: 'medium', client_name: '', client_phone: '', website: '' })
const current = computed(() => projects.value.find(p => p.id === form.project) || null)
const tried = ref(false)
const sending = ref(false)
const serverError = ref('')
const sent = ref(null)

// выбрали проект — подставляем рабочего, который его ведёт (можно поменять)
function pickProject(p) {
  form.project = p.id
  if (p.worker) form.assignee = p.worker
}

function resetTask() {
  const c = savedContact()
  Object.assign(form, {
    title: '', description: '', deadline: '', priority: 'medium', website: '',
    assignee: current.value?.worker ?? form.assignee,
    client_name: c.name || form.client_name, client_phone: c.phone || form.client_phone,
  })
  tried.value = false; serverError.value = ''; sent.value = null
}
// ещё одна задача — тот же проект и контакты, остальное с чистого листа
function again() { resetTask(); scrollTo('task') }

const errors = computed(() => {
  const e = {}
  const phone = form.client_phone.trim()
  const digits = phone.replace(/\D/g, '')
  if (!form.project) e.project = 'Выберите свой проект'
  if (form.title.trim().length < 3) e.title = 'Коротко напишите, что нужно сделать'
  if (!form.assignee) e.assignee = 'Выберите, кому отправить задачу'
  if (form.deadline && form.deadline < today) e.deadline = 'Срок не может быть в прошлом'
  if (form.client_name.trim().length < 2) e.client_name = 'Как к вам обращаться?'
  if (phone && (digits.length < 10 || digits.length > 15 || /[^\d+\-() ]/.test(phone))) e.client_phone = 'Номер вида +7 700 000 00 00'
  return e
})
const shownError = (f) => (tried.value ? errors.value[f] : '')

async function submit() {
  tried.value = true
  serverError.value = ''
  const firstBad = Object.keys(errors.value)[0]
  if (firstBad) {
    if (firstBad === 'project' || firstBad === 'assignee') return scrollTo('task')
    document.getElementById({ title: 't-title', deadline: 't-deadline', client_name: 't-name', client_phone: 't-phone' }[firstBad])?.focus()
    return
  }
  sending.value = true
  try {
    await api.post('/public/tasks/', {
      project: form.project, assignee: form.assignee,
      title: form.title.trim(), description: form.description.trim(),
      deadline: form.deadline || null, priority: form.priority,
      client_name: form.client_name.trim(), client_phone: form.client_phone.trim(), website: form.website,
    }, { silentError: true })
    localStorage.setItem(CONTACT_KEY, JSON.stringify({ name: form.client_name.trim(), phone: form.client_phone.trim() }))
    const w = workers.value.find(x => x.id === form.assignee)
    sent.value = { title: form.title.trim(), worker: w?.full_name || 'рабочего' }
    scrollTo('task')
  } catch (e) {
    const status = e.response?.status
    serverError.value = status === 429
      ? 'С вашего адреса отправлено слишком много задач. Попробуйте чуть позже.'
      : !e.response ? 'Нет связи с сервером. Проверьте интернет и попробуйте ещё раз.'
      : e.response.data?.detail || 'Не удалось отправить задачу. Проверьте поля.'
    // проект или рабочий могли пропасть с сайта — обновим списки
    if (status === 400) load()
  } finally { sending.value = false }
}

onMounted(() => {
  observer = new IntersectionObserver((entries) => {
    entries.forEach(en => {
      if (!en.isIntersecting) return
      const el = en.target
      el.classList.add('in')
      observer.unobserve(el)
      // задержка нужна только для поочерёдного появления — потом наведение должно реагировать сразу
      if (el.style.transitionDelay) setTimeout(() => { el.style.transitionDelay = '' }, 1400)
    })
  }, { threshold: 0.12, rootMargin: '0px 0px -40px 0px' })
  pending.splice(0).forEach(el => observer.observe(el))
  window.addEventListener('scroll', onScroll, { passive: true })
  onScroll()
  const c = savedContact()
  form.client_name = c.name || ''
  form.client_phone = c.phone || ''
  load()
})
onUnmounted(() => {
  observer?.disconnect()
  window.removeEventListener('scroll', onScroll)
})
</script>

<style scoped>
/* ---------- Каркас ---------- */
.landing { position: relative; min-height: 100vh; overflow-x: clip; }
.wrap { width: 100%; max-width: 1180px; margin: 0 auto; padding: 0 24px; }

.bg { position: fixed; inset: 0; pointer-events: none; z-index: 0; overflow: hidden; }
.blob { position: absolute; border-radius: 50%; filter: blur(90px); opacity: .45; will-change: transform; }
.b1 { width: 560px; height: 560px; background: #6366f1; top: -180px; right: -120px; animation: drift1 22s ease-in-out infinite alternate; }
.b2 { width: 480px; height: 480px; background: #22d3ee; top: 40%; left: -200px; opacity: .22; animation: drift2 26s ease-in-out infinite alternate; }
.b3 { width: 420px; height: 420px; background: #a855f7; bottom: -160px; right: 10%; opacity: .25; animation: drift3 30s ease-in-out infinite alternate; }
[data-theme='light'] .blob { opacity: .2; }
@keyframes drift1 { to { transform: translate(-120px, 90px) scale(1.12); } }
@keyframes drift2 { to { transform: translate(140px, -80px) scale(.9); } }
@keyframes drift3 { to { transform: translate(-90px, -120px) scale(1.15); } }

.landing > :not(.bg) { position: relative; z-index: 1; }

/* ---------- Шапка ---------- */
.lnav { position: sticky; top: 0; z-index: 20; padding-top: var(--safe-top); transition: background .3s, border-color .3s, box-shadow .3s; border-bottom: 1px solid transparent; }
.lnav.scrolled { background: var(--panel); backdrop-filter: blur(18px) saturate(1.4); -webkit-backdrop-filter: blur(18px) saturate(1.4); border-bottom-color: var(--stroke); box-shadow: 0 10px 30px -20px rgba(0,0,0,.5); }
.lnav-in { display: flex; align-items: center; justify-content: space-between; gap: 16px; height: 70px; }
.brand { display: flex; align-items: center; gap: 10px; background: none; border: 0; color: var(--text); cursor: pointer; padding: 0; }
.logo { width: 38px; height: 38px; border-radius: 12px; display: grid; place-items: center; color: #fff; background: var(--grad-brand); box-shadow: var(--brand-glow); transition: transform .3s cubic-bezier(.16,1,.3,1); }
.brand:hover .logo { transform: rotate(-8deg) scale(1.06); }
.logo.sm { width: 28px; height: 28px; border-radius: 9px; box-shadow: none; }
.brand-name { font-weight: 800; font-size: 18px; letter-spacing: -.02em; }
.links { display: flex; gap: 4px; }
.links button { background: none; border: 0; color: var(--muted); font-weight: 600; font-size: 14px; padding: 8px 14px; border-radius: 10px; cursor: pointer; transition: color .2s, background .2s; }
.links button:hover { color: var(--text); background: var(--hover); }
.login-btn { min-height: 40px; }

/* ---------- Первый экран ---------- */
.hero { display: grid; grid-template-columns: 1.1fr .9fr; gap: 48px; align-items: center; min-height: min(calc(100vh - 70px), 860px); padding-top: 30px; padding-bottom: 80px; }
.pill { display: inline-flex; align-items: center; gap: 10px; padding: 7px 14px; border-radius: 999px; font-size: 13px; font-weight: 600; color: var(--info-fg); background: var(--info-bg); border: 1px solid color-mix(in srgb, var(--brand) 30%, transparent); }
.pill-dot { width: 8px; height: 8px; border-radius: 50%; background: var(--c-emerald); animation: ping 2s infinite; }
@keyframes ping { 0% { box-shadow: 0 0 0 0 rgba(16,185,129,.6); } 70% { box-shadow: 0 0 0 8px rgba(16,185,129,0); } 100% { box-shadow: 0 0 0 0 rgba(16,185,129,0); } }
.hero-title { font-size: clamp(34px, 5.2vw, 60px); line-height: 1.06; letter-spacing: -.035em; font-weight: 800; margin: 22px 0 0; }
.grad-anim {
  background: linear-gradient(90deg, #6366f1, #a855f7, #22d3ee, #6366f1); background-size: 300% 100%;
  -webkit-background-clip: text; background-clip: text; color: transparent; animation: shimmer 8s linear infinite;
}
@keyframes shimmer { to { background-position: 300% 0; } }
.hero-sub { font-size: 18px; line-height: 1.6; color: var(--muted); max-width: 540px; margin: 22px 0 0; }
.hero-cta { display: flex; gap: 12px; flex-wrap: wrap; margin-top: 32px; }
.btn.big { min-height: 52px; padding: 14px 24px; font-size: 15px; border-radius: 14px; }
.btn.primary.big { box-shadow: 0 16px 40px -14px rgba(99,102,241,.8); }
.btn.primary.big:hover { transform: translateY(-2px); box-shadow: 0 22px 46px -14px rgba(99,102,241,.9); }
.stats { display: flex; align-items: center; gap: 22px; margin-top: 44px; flex-wrap: wrap; }
.stat { display: flex; flex-direction: column; gap: 2px; }
.stat b { font-size: 28px; font-weight: 800; letter-spacing: -.02em; }
.stat span { color: var(--muted); font-size: 13px; }
.stat-sep { width: 1px; height: 36px; background: var(--stroke-strong); }

.hero-visual { position: relative; height: 440px; }
.glass {
  background: color-mix(in srgb, var(--card) 78%, transparent); border: 1px solid var(--stroke-strong);
  backdrop-filter: blur(16px); -webkit-backdrop-filter: blur(16px); border-radius: 22px; box-shadow: var(--shadow);
}
.main-card { position: absolute; inset: 40px 30px 40px 20px; padding: 26px; display: flex; flex-direction: column; gap: 12px; animation: hover 7s ease-in-out infinite; }
@keyframes hover { 50% { transform: translateY(-10px); } }
.mock-project { display: inline-flex; align-items: center; gap: 6px; font-size: 13px; font-weight: 600; color: var(--info-fg); margin-top: 4px; }
.mock-title { font-size: 21px; font-weight: 800; letter-spacing: -.02em; }
.mock-line { height: 10px; border-radius: 6px; background: var(--neutral-bg); position: relative; overflow: hidden; }
.mock-line::after { content: ''; position: absolute; inset: 0; background: linear-gradient(90deg, transparent, color-mix(in srgb, var(--brand) 25%, transparent), transparent); transform: translateX(-100%); animation: sweep 2.8s ease-in-out infinite; }
.w90 { width: 90%; } .w70 { width: 70%; }
.w70::after { animation-delay: .3s; }
@keyframes sweep { to { transform: translateX(100%); } }
.mock-row { display: flex; gap: 8px; flex-wrap: wrap; margin-top: 4px; }
.mock-chip { display: inline-flex; align-items: center; gap: 6px; padding: 6px 11px; border-radius: 999px; font-size: 12px; font-weight: 600; background: var(--card-2); border: 1px solid var(--stroke); color: var(--muted); }
.mock-team { display: flex; align-items: center; margin-top: auto; }
.m-av { width: 36px; height: 36px; border-radius: 50%; display: grid; place-items: center; font-size: 12px; font-weight: 700; color: #fff; border: 3px solid var(--card); margin-right: -10px; }
.mock-team .muted { margin-left: 20px; }
.mock-progress { height: 6px; border-radius: 99px; background: var(--neutral-bg); overflow: hidden; }
.mock-progress span { display: block; height: 100%; width: 40%; border-radius: inherit; background: var(--grad-tech); animation: grow 4s cubic-bezier(.16,1,.3,1) infinite; }
@keyframes grow { 0% { width: 8%; } 60%, 100% { width: 100%; } }
.float-card { position: absolute; display: flex; align-items: center; gap: 12px; padding: 12px 16px; border-radius: 16px; font-size: 14px; }
.fc1 { right: -6px; top: 0; animation: hover 6s ease-in-out infinite .8s; }
.fc2 { left: -18px; bottom: 6px; animation: hover 8s ease-in-out infinite 1.6s; }
.fc-ico { width: 34px; height: 34px; border-radius: 11px; display: grid; place-items: center; }
.fc-ico.ok { background: var(--ok-bg); color: var(--ok-fg); }
.fc-ico.info { background: var(--info-bg); color: var(--info-fg); }

.scroll-hint { position: absolute; left: 50%; bottom: 18px; transform: translateX(-50%); width: 42px; height: 42px; border-radius: 50%; border: 1px solid var(--stroke-strong); background: var(--card-2); color: var(--muted); display: grid; place-items: center; cursor: pointer; animation: bob 2.2s ease-in-out infinite; }
@keyframes bob { 50% { transform: translate(-50%, 6px); } }

/* ---------- Секции ---------- */
.section { padding-top: 90px; padding-bottom: 30px; }
.section.last { padding-bottom: 100px; }
.sec-head { text-align: center; max-width: 640px; margin: 0 auto 40px; }
.sec-title { font-size: clamp(28px, 3.6vw, 40px); font-weight: 800; letter-spacing: -.03em; line-height: 1.15; margin: 10px 0 0; }
.sec-sub { font-size: 16px; line-height: 1.6; margin: 14px 0 0; }

/* появление при прокрутке */
.reveal { opacity: 0; transform: translateY(28px); transition: opacity .7s cubic-bezier(.16,1,.3,1), transform .7s cubic-bezier(.16,1,.3,1); }
.reveal.in { opacity: 1; transform: none; }

/* ---------- Блок «Новая задача» ---------- */
.task-grid { display: grid; grid-template-columns: .8fr 1.2fr; gap: 48px; align-items: start; }
.task-info { position: sticky; top: 100px; }
.perks { list-style: none; padding: 0; margin: 28px 0 0; display: flex; flex-direction: column; gap: 14px; }
.perks li { display: flex; align-items: center; gap: 12px; font-weight: 500; }
.perks li span { width: 34px; height: 34px; border-radius: 11px; display: grid; place-items: center; background: var(--info-bg); color: var(--info-fg); flex-shrink: 0; }
.form-card {
  position: relative; padding: 28px; border-radius: 26px; background: var(--card); border: 1px solid var(--stroke-strong);
  box-shadow: 0 40px 80px -40px rgba(99,102,241,.45), var(--shadow);
}
.form-card::before {
  content: ''; position: absolute; inset: -1px; border-radius: inherit; padding: 1px; pointer-events: none;
  background: linear-gradient(160deg, rgba(99,102,241,.7), transparent 40%, transparent 60%, rgba(34,211,238,.5));
  -webkit-mask: linear-gradient(#000 0 0) content-box, linear-gradient(#000 0 0); -webkit-mask-composite: xor; mask-composite: exclude;
}

/* поиск проекта (когда их много) */
.search { position: relative; margin-bottom: 4px; }
.s-ico { position: absolute; left: 14px; top: 50%; transform: translateY(-50%); color: var(--muted); pointer-events: none; }
.s-input { padding-left: 40px; padding-right: 40px; }
.s-clear { position: absolute; right: 8px; top: 50%; transform: translateY(-50%); width: 26px; height: 26px; border-radius: 8px; border: 0; background: var(--hover); color: var(--muted); display: grid; place-items: center; cursor: pointer; }

.ppick { display: grid; grid-template-columns: repeat(auto-fill, minmax(200px, 1fr)); gap: 8px; max-height: 300px; overflow-y: auto; padding: 2px; }
.sk { display: block; border-radius: 14px; background: linear-gradient(90deg, var(--neutral-bg) 25%, var(--hover) 50%, var(--neutral-bg) 75%); background-size: 200% 100%; animation: sk 1.4s ease-in-out infinite; }
.sk-opt { height: 56px; }
@keyframes sk { to { background-position: -200% 0; } }

/* ---------- Шаги ---------- */
.steps { display: grid; grid-template-columns: repeat(3, 1fr); gap: 18px; }
.step { position: relative; padding: 28px 24px; border-radius: 22px; background: var(--card); border: 1px solid var(--stroke); overflow: hidden; transition: opacity .7s cubic-bezier(.16,1,.3,1), transform .45s cubic-bezier(.16,1,.3,1), border-color .3s; }
.step.in:hover { transform: translateY(-4px); border-color: var(--stroke-strong); }
.step-num { position: absolute; right: 18px; top: 6px; font-size: 88px; font-weight: 800; line-height: 1; letter-spacing: -.05em; background: var(--grad-tech); -webkit-background-clip: text; background-clip: text; color: transparent; opacity: .16; }
.step-ico { width: 48px; height: 48px; border-radius: 15px; display: grid; place-items: center; color: #fff; background: var(--grad-brand); box-shadow: var(--brand-glow); }
.step h3 { margin: 18px 0 0; font-size: 18px; font-weight: 700; }
.step p { margin: 8px 0 0; line-height: 1.6; font-size: 14px; }

/* ---------- Окно задачи ---------- */
.tform { display: flex; flex-direction: column; gap: 12px; }
.field.bad .input { border-color: var(--c-red); box-shadow: 0 0 0 4px var(--bad-bg); }
.err { color: var(--bad-fg); font-size: 12.5px; font-weight: 500; animation: floatUp .3s cubic-bezier(.16,1,.3,1) both; }
.counter { font-size: 12px; color: var(--muted-2); font-variant-numeric: tabular-nums; }
.counter.warn { color: var(--warn-fg); }
.presets { display: flex; gap: 6px; flex-wrap: wrap; margin-top: 4px; }
.chip { border: 1px solid var(--stroke); background: var(--card-2); color: var(--muted); font-weight: 600; font-size: 12.5px; padding: 6px 11px; border-radius: 999px; cursor: pointer; transition: all .2s; }
.chip:hover { color: var(--text); border-color: var(--stroke-strong); }
.chip.on { background: var(--info-bg); color: var(--info-fg); border-color: var(--brand); }

.wpick { display: grid; grid-template-columns: repeat(auto-fill, minmax(190px, 1fr)); gap: 8px; }
.wopt, .urgent { display: flex; align-items: center; gap: 10px; padding: 10px 12px; border-radius: 14px; border: 1px solid var(--stroke); background: var(--input-bg); color: var(--text); cursor: pointer; text-align: left; transition: border-color .2s, background .2s, transform .2s, box-shadow .2s; min-width: 0; font: inherit; }
.wopt:hover, .urgent:hover { border-color: var(--stroke-strong); transform: translateY(-1px); }
.wopt.on { border-color: var(--brand); background: var(--info-bg); box-shadow: 0 0 0 3px color-mix(in srgb, var(--brand) 18%, transparent); }
.w-av { width: 34px; height: 34px; border-radius: 11px; display: grid; place-items: center; color: #fff; font-size: 12px; font-weight: 700; flex-shrink: 0; }
.w-txt { display: flex; flex-direction: column; min-width: 0; flex: 1; }
.w-txt b { font-size: 13.5px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.w-txt small { font-size: 12px; color: var(--muted); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }

.urgent { width: 100%; min-height: 46px; }
.u-ico { width: 32px; height: 32px; border-radius: 10px; display: grid; place-items: center; background: var(--neutral-bg); color: var(--muted); transition: all .25s; flex-shrink: 0; }
.u-switch { width: 40px; height: 24px; border-radius: 99px; background: var(--neutral-bg); border: 1px solid var(--stroke-strong); position: relative; flex-shrink: 0; transition: background .25s; }
.u-switch span { position: absolute; top: 2px; left: 2px; width: 18px; height: 18px; border-radius: 50%; background: #fff; box-shadow: 0 2px 6px rgba(0,0,0,.3); transition: transform .3s cubic-bezier(.16,1,.3,1); }
.urgent.on { border-color: var(--c-amber); background: var(--warn-bg); }
.urgent.on .u-ico { background: var(--c-amber); color: #fff; }
.urgent.on .u-switch { background: var(--c-amber); border-color: var(--c-amber); }
.urgent.on .u-switch span { transform: translateX(16px); }

.divider { display: flex; align-items: center; gap: 12px; margin: 4px 0 -2px; color: var(--muted-2); font-family: var(--font-mono); font-size: 10.5px; letter-spacing: .14em; text-transform: uppercase; }
.divider::before, .divider::after { content: ''; flex: 1; height: 1px; background: var(--stroke); }

.hp { position: absolute; left: -9999px; width: 1px; height: 1px; opacity: 0; }
.alert { display: flex; align-items: center; gap: 10px; padding: 12px 14px; border-radius: 12px; background: var(--bad-bg); color: var(--bad-fg); font-weight: 500; font-size: 14px; }

.success { display: flex; flex-direction: column; align-items: center; text-align: center; gap: 12px; padding: 20px 10px 10px; }
.success h3 { font-size: 24px; font-weight: 800; margin: 6px 0 0; letter-spacing: -.02em; }
.success p { max-width: 420px; line-height: 1.6; margin: 0 0 8px; }
.check-anim { width: 84px; height: 84px; }
.check-anim circle { fill: none; stroke: var(--c-emerald); stroke-width: 2.5; stroke-dasharray: 151; stroke-dashoffset: 151; animation: draw .7s cubic-bezier(.65,0,.45,1) forwards; }
.check-anim path { fill: none; stroke: var(--c-emerald); stroke-width: 3.5; stroke-linecap: round; stroke-linejoin: round; stroke-dasharray: 40; stroke-dashoffset: 40; animation: draw .45s cubic-bezier(.65,0,.45,1) .6s forwards; }
@keyframes draw { to { stroke-dashoffset: 0; } }

.swap-enter-active { transition: opacity .4s ease, transform .5s cubic-bezier(.16,1,.3,1); }
.swap-leave-active { transition: opacity .2s ease, transform .2s ease; }
.swap-enter-from { opacity: 0; transform: translateY(16px) scale(.98); }
.swap-leave-to { opacity: 0; transform: scale(.98); }

/* ---------- Подвал ---------- */
.lfoot { border-top: 1px solid var(--stroke); padding: 26px 0 calc(26px + var(--safe-bottom)); background: color-mix(in srgb, var(--bg) 70%, transparent); }
.flink { background: none; border: 0; padding: 0; color: var(--muted); font: inherit; cursor: pointer; transition: color .2s; }
.flink:hover { color: var(--text); }

/* ---------- Адаптив ---------- */
@media (max-width: 980px) {
  .hero { grid-template-columns: 1fr; min-height: auto; padding-top: 40px; gap: 30px; }
  .hero-visual { height: 380px; max-width: 520px; width: 100%; margin: 0 auto; }
  .scroll-hint { display: none; }
  .task-grid { grid-template-columns: 1fr; gap: 28px; }
  .task-info { position: static; }
}
@media (max-width: 760px) {
  .links { display: none; }
  .wrap { padding: 0 16px; }
  .steps { grid-template-columns: 1fr; }
  .hero-sub { font-size: 16px; }
  .stats { gap: 16px; }
  .stat b { font-size: 24px; }
  .section { padding-top: 64px; }
  .sec-head { margin-bottom: 28px; }
  .wrap-m { flex-direction: column; align-items: flex-start; }
  .form-card { padding: 20px 16px; border-radius: 22px; }
}
@media (max-width: 480px) {
  .hero-visual { height: 330px; }
  .main-card { inset: 34px 8px 34px 8px; padding: 20px; }
  .fc1 { right: 0; } .fc2 { left: 0; }
  .hero-cta .btn { flex: 1 1 100%; }
  .brand-name { font-size: 16px; }
}
</style>
