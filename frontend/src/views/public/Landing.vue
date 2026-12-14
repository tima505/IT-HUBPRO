<template>
  <div class="landing">
    <div class="bg" aria-hidden="true"><span class="blob b1"></span><span class="blob b2"></span></div>

    <!-- ===== Шапка ===== -->
    <header class="lnav" :class="{ scrolled }">
      <div class="wrap lnav-in">
        <div class="brand">
          <span class="logo"><Icon name="code" :size="20" :stroke-width="2.2" /></span>
          <span class="brand-name">IT Hub<span class="grad-text">Pro</span></span>
        </div>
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

    <main class="wrap page">
      <!-- ===== Заголовок и главная кнопка ===== -->
      <div class="page-head animate-in">
        <div>
          <h1 class="title">Задачи по проектам</h1>
          <p class="muted sub">Создайте задачу — она сразу попадёт выбранному рабочему. Регистрироваться не нужно.</p>
        </div>
        <button class="btn primary big" :disabled="!projects.length" @click="openCreate">
          <Icon name="plus" :size="19" /> Создать задачу
        </button>
      </div>

      <transition name="pop">
        <div v-if="notice" class="notice" role="status">
          <Icon name="check-circle" :size="18" />
          <span class="grow">{{ notice }}</span>
          <button class="btn ghost sm icon-btn" aria-label="Закрыть" @click="notice = ''"><Icon name="close" :size="14" /></button>
        </div>
      </transition>

      <!-- ===== Фильтры ===== -->
      <div v-if="projects.length" class="toolbar animate-in d1">
        <div class="chips">
          <button class="chip" :class="{ on: filterProject === null }" @click="filterProject = null">
            Все проекты <span class="cnt">{{ tasks.length }}</span>
          </button>
          <button v-for="p in projects" :key="p.id" class="chip" :class="{ on: filterProject === p.id }" @click="filterProject = p.id">
            {{ p.name }} <span class="cnt">{{ countFor(p.id) }}</span>
          </button>
        </div>
        <div class="segmented">
          <button v-for="f in statusFilters" :key="f.v" :class="{ active: filterStatus === f.v }" @click="filterStatus = f.v">{{ f.label }}</button>
        </div>
      </div>

      <!-- ===== Список задач ===== -->
      <div v-if="loading" class="tlist">
        <div v-for="i in 3" :key="i" class="titem sk-item"><span class="sk sk-l1"></span><span class="sk sk-l2"></span></div>
      </div>

      <div v-else-if="loadError" class="card empty">
        <div class="empty-ico"><Icon name="alert" :size="22" /></div>
        Не удалось загрузить задачи.
        <button class="btn sm" @click="load()">Попробовать снова</button>
      </div>

      <div v-else-if="!projects.length" class="card empty">
        <div class="empty-ico"><Icon name="folder" :size="22" /></div>
        Сейчас нет открытых проектов.
      </div>

      <div v-else-if="!visible.length" class="card empty">
        <div class="empty-ico"><Icon name="kanban" :size="22" /></div>
        {{ tasks.length ? 'Здесь задач нет — попробуйте другой фильтр.' : 'Задач пока нет.' }}
        <button class="btn primary sm" @click="openCreate"><Icon name="plus" :size="15" /> Создать задачу</button>
      </div>

      <transition-group v-else name="list" tag="div" class="tlist">
        <article v-for="t in visible" :key="t.id" :data-task="t.id" class="titem" :class="['st-' + t.status, { flash: t.id === highlight }]"
          @click="expanded[t.id] = !expanded[t.id]">
          <span class="st-dot"></span>
          <div class="grow t-main">
            <div class="t-row">
              <h3 class="t-title">{{ t.title }}</h3>
              <span v-if="t.priority === 'high'" class="badge amber"><Icon name="zap" :size="12" /> срочно</span>
            </div>
            <p v-if="t.description" class="t-desc" :class="{ open: expanded[t.id] }">{{ t.description }}</p>
            <div class="t-meta">
              <span class="m"><Icon name="folder" :size="14" /> {{ t.project_name }}</span>
              <span class="m"><span class="av" :style="{ background: gradFor(t.assignee) }">{{ initials(t.assignee_name) }}</span> {{ t.assignee_name }}</span>
              <span v-if="t.deadline" class="m" :class="deadlineCls(t)"><Icon name="calendar" :size="14" /> до {{ formatDate(t.deadline) }}</span>
              <span class="m muted-2"><Icon name="clock" :size="14" /> {{ ago(t.created_at) }}</span>
            </div>
          </div>
          <span class="status" :class="'s-' + t.status">{{ t.status_display }}</span>
        </article>
      </transition-group>
      <!-- ===== Создание задачи: форма внизу, кнопка вверху плавно ведёт сюда ===== -->
      <section v-if="projects.length" ref="formSec" class="form-sec">
        <div class="eyebrow">Новая задача</div>
        <h2 class="form-title">Создать задачу</h2>
        <div class="form-card">
          <form class="tform" novalidate @submit.prevent="submit">
            <div class="field" :class="{ bad: shownError('project') }">
              <label>Проект *</label>
              <div class="pick">
                <button v-for="p in projects" :key="p.id" type="button" class="opt" :class="{ on: form.project === p.id }" @click="pickProject(p)">
                  <span class="o-av" :style="{ background: gradFor(p.id) }">{{ initials(p.name) }}</span>
                  <span class="o-txt"><b>{{ p.name }}</b></span>
                </button>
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
                <span class="counter">{{ form.description.length }} / 3000</span>
              </label>
              <textarea id="t-desc" v-model="form.description" class="input" rows="3" maxlength="3000"
                placeholder="Где, что именно и как должно быть. Можно вставить ссылки."></textarea>
            </div>

            <div class="field" :class="{ bad: shownError('assignee') }">
              <label>Кому отправить *</label>
              <div class="pick">
                <button v-for="w in workers" :key="w.id" type="button" class="opt" :class="{ on: form.assignee === w.id }" @click="form.assignee = w.id">
                  <span class="o-av round" :style="{ background: gradFor(w.id) }">{{ initials(w.full_name) }}</span>
                  <span class="o-txt">
                    <b>{{ w.full_name }}</b>
                    <small>{{ currentProject && w.id === currentProject.worker ? 'ведёт этот проект' : (w.specialty || 'Разработчик') }}</small>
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
                  <button v-for="p in presets" :key="p.label" type="button" class="chip sm" :class="{ on: form.deadline === (p.days === null ? '' : addDays(p.days)) }"
                    @click="form.deadline = p.days === null ? '' : addDays(p.days)">{{ p.label }}</button>
                </div>
                <small v-if="shownError('deadline')" class="err">{{ shownError('deadline') }}</small>
              </div>
              <div class="field">
                <label>Срочность</label>
                <button type="button" class="opt urgent" :class="{ on: form.priority === 'high' }" @click="form.priority = form.priority === 'high' ? 'medium' : 'high'">
                  <span class="u-ico"><Icon name="zap" :size="17" /></span>
                  <span class="o-txt"><b>Срочно</b><small>{{ form.priority === 'high' ? 'высокий приоритет' : 'нажмите, если горит' }}</small></span>
                  <span class="u-switch"><span></span></span>
                </button>
              </div>
            </div>

            <!-- ловушка для ботов: человек это поле не видит -->
            <input v-model="form.website" class="hp" type="text" name="website" tabindex="-1" autocomplete="off" aria-hidden="true" />

            <transition name="pop">
              <div v-if="serverError" class="alert" role="alert"><Icon name="alert" :size="17" /> {{ serverError }}</div>
            </transition>

            <div class="row gap-8 actions">
              <button class="btn primary big grow" :disabled="sending">
                <span v-if="sending" class="spinner"></span>
                <template v-else>Отправить задачу <Icon name="send" :size="17" /></template>
              </button>
            </div>
          </form>
        </div>
      </section>
    </main>

  </div>
</template>

<script setup>
import { ref, reactive, computed, nextTick, onMounted, onUnmounted } from 'vue'
import api, { formatDate } from '../../api'
import { useAuth } from '../../stores/auth'
import { theme, toggleTheme } from '../../theme'
import Icon from '../../components/Icon.vue'

const auth = useAuth()

const scrolled = ref(false)
function onScroll() { scrolled.value = window.scrollY > 8 }

// ---------- Данные ----------
const projects = ref([])
const workers = ref([])
const tasks = ref([])
const loading = ref(true)
const loadError = ref(false)
const expanded = reactive({})
const highlight = ref(null)
const notice = ref('')

const GRADS = [
  'linear-gradient(135deg,#6366f1,#a855f7)', 'linear-gradient(135deg,#06b6d4,#6366f1)',
  'linear-gradient(135deg,#ec4899,#8b5cf6)', 'linear-gradient(135deg,#10b981,#0ea5e9)',
  'linear-gradient(135deg,#f59e0b,#ef4444)', 'linear-gradient(135deg,#8b5cf6,#22d3ee)',
]
const gradFor = (id) => GRADS[(id || 0) % GRADS.length]
function initials(n) {
  const parts = String(n || '?').trim().split(/\s+/).filter(Boolean)
  return (parts.length > 1 ? parts[0][0] + parts[1][0] : parts[0].slice(0, 2)).toUpperCase()
}
function ago(iso) {
  const min = Math.round((Date.now() - new Date(iso)) / 60000)
  if (min < 1) return 'только что'
  if (min < 60) return `${min} мин назад`
  const h = Math.round(min / 60)
  if (h < 24) return `${h} ч назад`
  return new Date(iso).toLocaleDateString('ru-RU', { day: '2-digit', month: '2-digit', year: 'numeric' })
}

// ---------- Фильтры ----------
const filterProject = ref(null)
const filterStatus = ref('all')
const statusFilters = [{ v: 'all', label: 'Все' }, { v: 'active', label: 'В работе' }, { v: 'done', label: 'Готово' }]
const countFor = (id) => tasks.value.filter(t => t.project === id).length
const visible = computed(() => tasks.value.filter(t =>
  (filterProject.value === null || t.project === filterProject.value) &&
  (filterStatus.value === 'all' || (filterStatus.value === 'done' ? t.status === 'done' : t.status !== 'done'))))

const pad = (n) => String(n).padStart(2, '0')
const iso = (d) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`
function addDays(days) { const d = new Date(); d.setDate(d.getDate() + days); return iso(d) }
const today = iso(new Date())
const maxDate = addDays(3 * 365)
function deadlineCls(t) {
  if (t.status === 'done') return ''
  return t.deadline < today ? 'bad' : t.deadline === today ? 'warn' : ''
}

async function load(quiet = false) {
  if (!quiet) { loading.value = true; loadError.value = false }
  try {
    const [site, list] = await Promise.all([api.get('/public/site/'), api.get('/public/tasks/')])
    projects.value = site.data.projects
    workers.value = site.data.workers
    tasks.value = list.data
    if (filterProject.value !== null && !projects.value.some(p => p.id === filterProject.value)) filterProject.value = null
    // проект или рабочий пропали с сайта — сбросить выбор в форме; единственный проект — выбрать сразу
    if (form.project && !projects.value.some(p => p.id === form.project)) form.project = null
    if (form.assignee && !workers.value.some(w => w.id === form.assignee)) form.assignee = null
    if (!form.project && projects.value.length === 1) pickProject(projects.value[0])
  } catch {
    if (!quiet) loadError.value = true
  } finally { loading.value = false }
}

// ---------- Создание задачи ----------
const presets = [
  { label: 'Без срока', days: null }, { label: 'Завтра', days: 1 },
  { label: 'Неделя', days: 7 }, { label: 'Месяц', days: 30 },
]
const formSec = ref(null)
const form = reactive({ project: null, title: '', description: '', assignee: null, deadline: '', priority: 'medium', website: '' })
const currentProject = computed(() => projects.value.find(p => p.id === form.project) || null)
const tried = ref(false)
const sending = ref(false)
const serverError = ref('')

// выбрали проект — подставляем рабочего, который его ведёт (можно поменять)
function pickProject(p) {
  form.project = p.id
  if (p.worker) form.assignee = p.worker
}

// плавно вниз к форме; набранное не стираем. Проект из фильтра (или единственный) — сразу выбран
function openCreate() {
  if (!form.project) {
    const p = projects.value.find(x => x.id === filterProject.value) || (projects.value.length === 1 ? projects.value[0] : null)
    if (p) pickProject(p)
  }
  const el = formSec.value
  if (!el) return
  window.scrollTo({ top: el.getBoundingClientRect().top + window.scrollY - 84, behavior: 'smooth' })
  // курсор в поле — когда прокрутка закончится, чтобы страница не дёрнулась
  setTimeout(() => document.getElementById('t-title')?.focus({ preventScroll: true }), 650)
}

// плавно к задаче в списке и подсветить её
async function showTask(id) {
  await nextTick()
  const el = document.querySelector(`[data-task="${id}"]`)
  if (el) window.scrollTo({ top: el.getBoundingClientRect().top + window.scrollY - 120, behavior: 'smooth' })
  highlight.value = id
  setTimeout(() => { if (highlight.value === id) highlight.value = null }, 2600)
}

const errors = computed(() => {
  const e = {}
  if (!form.project) e.project = 'Выберите проект'
  if (form.title.trim().length < 3) e.title = 'Коротко напишите, что нужно сделать'
  if (!form.assignee) e.assignee = 'Выберите, кому отправить задачу'
  if (form.deadline && form.deadline < today) e.deadline = 'Срок не может быть в прошлом'
  return e
})
const shownError = (f) => (tried.value ? errors.value[f] : '')

async function submit() {
  tried.value = true
  serverError.value = ''
  if (Object.keys(errors.value).length) {
    if (errors.value.title) document.getElementById('t-title')?.focus()
    return
  }
  sending.value = true
  try {
    const { data } = await api.post('/public/tasks/', {
      project: form.project, assignee: form.assignee,
      title: form.title.trim(), description: form.description.trim(),
      deadline: form.deadline || null, priority: form.priority, website: form.website,
    }, { silentError: true })
    const w = workers.value.find(x => x.id === form.assignee)
    notice.value = `Задача «${form.title.trim()}» отправлена: ${w?.full_name || 'рабочему'}.`
    // проект и рабочий остаются — удобно добавить следующую задачу
    Object.assign(form, { title: '', description: '', deadline: '', priority: 'medium', website: '' })
    tried.value = false
    filterProject.value = form.project
    filterStatus.value = 'all'
    await load(true)
    showTask(data.id)
  } catch (e) {
    const status = e.response?.status
    serverError.value = status === 429
      ? 'Слишком много задач подряд. Попробуйте чуть позже.'
      : !e.response ? 'Нет связи с сервером. Проверьте интернет и попробуйте ещё раз.'
      : e.response.data?.detail || 'Не удалось отправить задачу. Проверьте поля.'
    // проект или рабочий могли пропасть с сайта — обновим списки
    if (status === 400) load(true)
  } finally { sending.value = false }
}

// статусы задач обновляются сами: рабочий двигает их у себя на доске
let timer = null
onMounted(() => {
  window.addEventListener('scroll', onScroll, { passive: true })
  load()
  timer = setInterval(() => { if (!document.hidden) load(true) }, 30000)
})
onUnmounted(() => {
  window.removeEventListener('scroll', onScroll)
  clearInterval(timer)
})
</script>

<style scoped>
/* ---------- Каркас ---------- */
.landing { position: relative; min-height: 100vh; overflow-x: clip; }
.wrap { width: 100%; max-width: 1000px; margin: 0 auto; padding: 0 24px; }
.bg { position: fixed; inset: 0; pointer-events: none; z-index: 0; overflow: hidden; }
.blob { position: absolute; border-radius: 50%; filter: blur(100px); opacity: .3; }
.b1 { width: 520px; height: 520px; background: #6366f1; top: -220px; right: -140px; animation: drift1 24s ease-in-out infinite alternate; }
.b2 { width: 440px; height: 440px; background: #22d3ee; bottom: -220px; left: -180px; opacity: .15; animation: drift2 28s ease-in-out infinite alternate; }
[data-theme='light'] .blob { opacity: .14; }
@keyframes drift1 { to { transform: translate(-90px, 70px) scale(1.1); } }
@keyframes drift2 { to { transform: translate(110px, -60px) scale(.92); } }
.landing > :not(.bg) { position: relative; z-index: 1; }

/* ---------- Шапка ---------- */
.lnav { position: sticky; top: 0; z-index: 20; padding-top: var(--safe-top); border-bottom: 1px solid transparent; transition: background .3s, border-color .3s; }
.lnav.scrolled { background: var(--panel); backdrop-filter: blur(18px); -webkit-backdrop-filter: blur(18px); border-bottom-color: var(--stroke); }
.lnav-in { display: flex; align-items: center; justify-content: space-between; gap: 16px; height: 68px; }
.brand { display: flex; align-items: center; gap: 10px; }
.logo { width: 38px; height: 38px; border-radius: 12px; display: grid; place-items: center; color: #fff; background: var(--grad-brand); box-shadow: var(--brand-glow); }
.brand-name { font-weight: 800; font-size: 18px; letter-spacing: -.02em; }
.login-btn { min-height: 40px; }

/* ---------- Заголовок ---------- */
.page { padding-top: 34px; padding-bottom: 80px; }
.page-head { display: flex; align-items: flex-end; justify-content: space-between; gap: 20px; flex-wrap: wrap; }
.title { font-size: clamp(28px, 4vw, 40px); font-weight: 800; letter-spacing: -.03em; margin: 0; }
.sub { margin: 8px 0 0; font-size: 15px; line-height: 1.55; max-width: 520px; }
.btn.big { min-height: 50px; padding: 12px 22px; font-size: 15px; border-radius: 14px; }
.btn.primary.big { box-shadow: 0 16px 40px -14px rgba(99,102,241,.8); }
.btn.primary.big:hover:not(:disabled) { transform: translateY(-2px); }

.notice { display: flex; align-items: center; gap: 10px; margin-top: 20px; padding: 10px 10px 10px 16px; border-radius: 14px; background: var(--ok-bg); color: var(--ok-fg); font-weight: 600; font-size: 14px; }

/* ---------- Фильтры ---------- */
.toolbar { display: flex; align-items: center; justify-content: space-between; gap: 12px; margin: 28px 0 16px; flex-wrap: wrap; }
.chips { display: flex; gap: 6px; overflow-x: auto; scrollbar-width: none; min-width: 0; flex: 1; padding: 2px; }
.chips::-webkit-scrollbar { display: none; }
.chip { display: inline-flex; align-items: center; gap: 6px; flex-shrink: 0; border: 1px solid var(--stroke); background: var(--card-2); color: var(--muted); font-weight: 600; font-size: 13px; padding: 8px 13px; border-radius: 999px; cursor: pointer; transition: all .2s; font-family: inherit; }
.chip:hover { color: var(--text); border-color: var(--stroke-strong); }
.chip.on { background: var(--info-bg); color: var(--info-fg); border-color: var(--brand); }
.chip.sm { padding: 5px 10px; font-size: 12.5px; }
.cnt { font-size: 11.5px; opacity: .7; font-variant-numeric: tabular-nums; }

/* ---------- Список ---------- */
.tlist { display: flex; flex-direction: column; gap: 10px; position: relative; }
.titem {
  display: flex; align-items: flex-start; gap: 14px; padding: 16px 18px; border-radius: 18px; cursor: pointer;
  background: var(--card); border: 1px solid var(--stroke); transition: border-color .25s, transform .25s, box-shadow .25s;
}
.titem:hover { border-color: var(--stroke-strong); transform: translateY(-2px); box-shadow: 0 18px 40px -28px rgba(0,0,0,.7); }
.titem.flash { animation: flash 2.4s ease; }
@keyframes flash { 0%, 30% { border-color: var(--brand); box-shadow: 0 0 0 4px var(--info-bg); } 100% { border-color: var(--stroke); box-shadow: none; } }
.st-dot { width: 10px; height: 10px; border-radius: 50%; margin-top: 7px; flex-shrink: 0; background: var(--muted-2); }
.st-in_progress .st-dot { background: var(--c-amber); box-shadow: 0 0 0 4px var(--warn-bg); }
.st-review .st-dot { background: var(--brand); box-shadow: 0 0 0 4px var(--info-bg); }
.st-done .st-dot { background: var(--c-emerald); }
.st-done .t-title { color: var(--muted); }
.t-main { min-width: 0; }
.t-row { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.t-title { margin: 0; font-size: 16px; font-weight: 700; letter-spacing: -.01em; overflow-wrap: anywhere; }
.t-desc { margin: 6px 0 0; font-size: 14px; line-height: 1.55; color: var(--muted); white-space: pre-wrap; overflow-wrap: anywhere;
  display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }
.t-desc.open { display: block; }
.t-meta { display: flex; flex-wrap: wrap; gap: 6px 16px; margin-top: 10px; font-size: 13px; color: var(--muted); }
.m { display: inline-flex; align-items: center; gap: 6px; }
.m.bad { color: var(--bad-fg); font-weight: 600; }
.m.warn { color: var(--warn-fg); font-weight: 600; }
.muted-2 { color: var(--muted-2); }
.av { width: 20px; height: 20px; border-radius: 50%; display: grid; place-items: center; color: #fff; font-size: 9px; font-weight: 700; }
.status { flex-shrink: 0; font-size: 12px; font-weight: 700; padding: 5px 11px; border-radius: 999px; background: var(--neutral-bg); color: var(--neutral-fg); white-space: nowrap; }
.s-in_progress { background: var(--warn-bg); color: var(--warn-fg); }
.s-review { background: var(--info-bg); color: var(--info-fg); }
.s-done { background: var(--ok-bg); color: var(--ok-fg); }

.sk-item { flex-direction: column; gap: 10px; cursor: default; }
.sk { display: block; border-radius: 8px; background: linear-gradient(90deg, var(--neutral-bg) 25%, var(--hover) 50%, var(--neutral-bg) 75%); background-size: 200% 100%; animation: sk 1.4s ease-in-out infinite; }
.sk-l1 { width: 55%; height: 16px; } .sk-l2 { width: 35%; height: 12px; }
@keyframes sk { to { background-position: -200% 0; } }

/* ---------- Блок формы ---------- */
.form-sec { margin-top: 56px; scroll-margin-top: 84px; }
.form-title { font-size: clamp(22px, 3vw, 28px); font-weight: 800; letter-spacing: -.02em; margin: 6px 0 16px; }
.form-card {
  position: relative; padding: 26px; border-radius: 24px; background: var(--card); border: 1px solid var(--stroke-strong);
  box-shadow: 0 40px 80px -44px rgba(99,102,241,.45), var(--shadow);
}
.form-card::before {
  content: ''; position: absolute; inset: -1px; border-radius: inherit; padding: 1px; pointer-events: none;
  background: linear-gradient(160deg, rgba(99,102,241,.6), transparent 40%, transparent 60%, rgba(34,211,238,.4));
  -webkit-mask: linear-gradient(#000 0 0) content-box, linear-gradient(#000 0 0); -webkit-mask-composite: xor; mask-composite: exclude;
}

/* ---------- Форма ---------- */
.tform { display: flex; flex-direction: column; gap: 12px; }
.field.bad .input { border-color: var(--c-red); box-shadow: 0 0 0 4px var(--bad-bg); }
.err { color: var(--bad-fg); font-size: 12.5px; font-weight: 500; animation: floatUp .3s cubic-bezier(.16,1,.3,1) both; }
.counter { font-size: 12px; color: var(--muted-2); font-variant-numeric: tabular-nums; }
.presets { display: flex; gap: 6px; flex-wrap: wrap; margin-top: 4px; }
.pick { display: grid; grid-template-columns: repeat(auto-fill, minmax(190px, 1fr)); gap: 8px; max-height: 240px; overflow-y: auto; padding: 2px; }
.opt { display: flex; align-items: center; gap: 10px; padding: 10px 12px; border-radius: 14px; border: 1px solid var(--stroke); background: var(--input-bg); color: var(--text); cursor: pointer; text-align: left; transition: border-color .2s, background .2s, box-shadow .2s; min-width: 0; font: inherit; }
.opt:hover { border-color: var(--stroke-strong); }
.opt.on { border-color: var(--brand); background: var(--info-bg); box-shadow: 0 0 0 3px color-mix(in srgb, var(--brand) 18%, transparent); }
.o-av { width: 34px; height: 34px; border-radius: 11px; display: grid; place-items: center; color: #fff; font-size: 12px; font-weight: 700; flex-shrink: 0; }
.o-av.round { border-radius: 50%; }
.o-txt { display: flex; flex-direction: column; min-width: 0; flex: 1; }
.o-txt b { font-size: 13.5px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.o-txt small { font-size: 12px; color: var(--muted); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }

.urgent { width: 100%; min-height: 46px; }
.u-ico { width: 32px; height: 32px; border-radius: 10px; display: grid; place-items: center; background: var(--neutral-bg); color: var(--muted); transition: all .25s; flex-shrink: 0; }
.u-switch { width: 40px; height: 24px; border-radius: 99px; background: var(--neutral-bg); border: 1px solid var(--stroke-strong); position: relative; flex-shrink: 0; transition: background .25s; }
.u-switch span { position: absolute; top: 2px; left: 2px; width: 18px; height: 18px; border-radius: 50%; background: #fff; box-shadow: 0 2px 6px rgba(0,0,0,.3); transition: transform .3s cubic-bezier(.16,1,.3,1); }
.urgent.on { border-color: var(--c-amber); background: var(--warn-bg); box-shadow: none; }
.urgent.on .u-ico { background: var(--c-amber); color: #fff; }
.urgent.on .u-switch { background: var(--c-amber); border-color: var(--c-amber); }
.urgent.on .u-switch span { transform: translateX(16px); }

.hp { position: absolute; left: -9999px; width: 1px; height: 1px; opacity: 0; }
.alert { display: flex; align-items: center; gap: 10px; padding: 12px 14px; border-radius: 12px; background: var(--bad-bg); color: var(--bad-fg); font-weight: 500; font-size: 14px; }
.actions { margin-top: 4px; }

/* ---------- Адаптив ---------- */
@media (max-width: 640px) {
  .wrap { padding: 0 16px; }
  .page { padding-top: 20px; }
  .page-head .btn { width: 100%; }
  .form-card { padding: 18px 14px; border-radius: 20px; }
  .toolbar { flex-direction: column; align-items: stretch; }
  .titem { padding: 14px; gap: 10px; }
  .status { font-size: 11px; padding: 4px 9px; }
  .brand-name { font-size: 16px; }
}
</style>
