<template>
  <div class="crm">
    <!-- Сводка -->
    <div class="summary">
      <div class="s-item"><span class="muted small">Клиентов в базе</span><b class="mono">{{ stats?.total ?? '—' }}</b></div>
      <div class="s-item"><span class="muted small">Конверсия в договор</span><b class="mono">{{ stats?.conversion != null ? stats.conversion + '%' : '—' }}</b></div>
      <div class="s-item" :class="{ hot: stats?.to_contact_today }">
        <span class="small">Связаться сегодня</span><b class="mono">{{ stats?.to_contact_today ?? '—' }}</b>
      </div>
      <div class="s-item"><span class="muted small">Бюджет в работе</span><b class="mono">{{ money(pipelineBudget) }}</b></div>
    </div>

    <!-- Панель -->
    <div class="toolbar">
      <div class="search">
        <Icon name="search" :size="17" />
        <input v-model="q" class="input" placeholder="Имя, телефон, e-mail…" />
      </div>
      <select v-model="responsible" class="select input fsel">
        <option value="">Все ответственные</option>
        <option value="me">Мои клиенты</option>
        <option v-for="u in admins" :key="u.id" :value="String(u.id)">{{ u.full_name || u.username }}</option>
      </select>
      <div class="segmented">
        <button :class="{ active: view === 'board' }" @click="view = 'board'"><Icon name="kanban" :size="14" /> Воронка</button>
        <button :class="{ active: view === 'list' }" @click="view = 'list'"><Icon name="list-checks" :size="14" /> Список</button>
      </div>
      <button class="btn primary" @click="openNew('new')"><Icon name="plus" :size="18" /> Клиент</button>
    </div>

    <!-- Воронка -->
    <div v-if="view === 'board'" class="board">
      <section v-for="s in statuses" :key="s.value" class="column" :class="s.value">
        <header class="col-head">
          <div class="row gap-8"><span class="cdot"></span><b>{{ s.label }}</b><span class="count mono">{{ board[s.value]?.length || 0 }}</span></div>
          <button class="btn ghost sm icon-btn" :title="`Добавить в «${s.label}»`" @click="openNew(s.value)"><Icon name="plus" :size="16" /></button>
        </header>
        <div v-if="colBudget(s.value)" class="col-sum muted small mono">{{ money(colBudget(s.value)) }}</div>
        <draggable v-model="board[s.value]" item-key="id" group="clients" class="col-body" ghost-class="drag-ghost"
                   :animation="180" :delay="180" :delay-on-touch-only="true" @start="dragging = true" @end="dragging = false"
                   @change="(e) => onChange(s.value, e)">
          <template #item="{ element: c }">
            <article class="ccard" @click="openClient(c)">
              <b class="c-name">{{ c.name }}</b>
              <span v-if="c.contact_person || c.phone" class="muted small ellipsis">{{ [c.contact_person, c.phone].filter(Boolean).join(' · ') }}</span>
              <div class="c-foot">
                <span v-if="c.budget" class="mono small">{{ money(c.budget) }}</span>
                <span v-if="c.contact_state" class="badge" :class="c.contact_state === 'overdue' ? 'red' : 'amber'">
                  <Icon name="phone" :size="11" /> {{ c.contact_state === 'overdue' ? 'просрочен' : c.contact_state === 'today' ? 'сегодня' : shortDate(c.next_contact) }}
                </span>
                <span class="grow"></span>
                <span v-if="c.projects_count" class="muted small"><Icon name="folder" :size="12" /> {{ c.projects_count }}</span>
                <span v-if="c.responsible_name" class="avatar xs" :title="c.responsible_name">{{ initials(c.responsible_name) }}</span>
              </div>
            </article>
          </template>
          <template #footer>
            <div v-if="!board[s.value]?.length" class="col-empty muted small">{{ loaded ? 'Перетащите сюда' : 'Загрузка…' }}</div>
          </template>
        </draggable>
      </section>
    </div>

    <!-- Список -->
    <div v-else class="card tight">
      <table class="table">
        <thead><tr><th>Клиент</th><th>Контакт</th><th>Статус</th><th>Источник</th><th>Ответственный</th><th>Связаться</th><th class="ta-r">Бюджет</th></tr></thead>
        <tbody>
          <tr v-for="c in clients" :key="c.id" class="clickable" @click="openClient(c)">
            <td><b>{{ c.name }}</b><div v-if="c.projects_count" class="muted small">проектов: {{ c.projects_count }}</div></td>
            <td class="muted">{{ [c.contact_person, c.phone].filter(Boolean).join(' · ') || '—' }}</td>
            <td><span class="badge st" :class="c.status">{{ c.status_display }}</span></td>
            <td class="muted">{{ c.source_display }}</td>
            <td class="muted">{{ c.responsible_name || '—' }}</td>
            <td><span v-if="c.next_contact" :class="{ bad: c.contact_state === 'overdue' }">{{ formatDate(c.next_contact) }}</span><span v-else class="muted">—</span></td>
            <td class="ta-r mono">{{ c.budget ? money(c.budget) : '—' }}</td>
          </tr>
          <tr v-if="loaded && !clients.length"><td colspan="7" class="muted center" style="padding: 28px">Клиентов не найдено</td></tr>
        </tbody>
      </table>
    </div>

    <ClientModal v-model="modal" :client-id="currentId" :defaults="defaults" :statuses="statuses" :sources="sources"
                 :admins="admins" @saved="onSaved" @deleted="reload" />
  </div>
</template>

<script setup>
import { ref, reactive, computed, watch, onMounted, onUnmounted } from 'vue'
import draggable from 'vuedraggable'
import api, { money, formatDate } from '../../api'
import Icon from '../../components/Icon.vue'
import ClientModal from '../../components/ClientModal.vue'

const statuses = ref([])
const sources = ref([])
const admins = ref([])
const clients = ref([])
const stats = ref(null)
const board = reactive({})
const loaded = ref(false)
const view = ref(localGet('crm.view') || 'board')
const q = ref('')
const responsible = ref('')
const modal = ref(false)
const currentId = ref(null)
const defaults = ref({})
const dragging = ref(false)

function localGet(k) { try { return localStorage.getItem(k) } catch { return null } }
watch(view, (v) => { try { localStorage.setItem('crm.view', v) } catch { /* ignore */ } })

const OPEN = ['new', 'contacted', 'meeting', 'proposal']
const pipelineBudget = computed(() => clients.value.filter(c => OPEN.includes(c.status)).reduce((a, c) => a + Number(c.budget || 0), 0))
const colBudget = (s) => (board[s] || []).reduce((a, c) => a + Number(c.budget || 0), 0)

async function load() {
  const params = {}
  if (q.value.trim()) params.q = q.value.trim()
  if (responsible.value) params.responsible = responsible.value
  const [c, st] = await Promise.all([api.get('/clients/', { params }), api.get('/clients/stats/')])
  clients.value = c.data
  stats.value = st.data
  for (const s of statuses.value) board[s.value] = c.data.filter(x => x.status === s.value)
  loaded.value = true
}
const reload = () => load()
let t = null
watch(q, () => { clearTimeout(t); t = setTimeout(load, 300) })
watch(responsible, load)

async function onChange(status, e) {
  if (!e.added && !e.moved) return
  const ids = board[status].map(c => c.id)
  try {
    await api.post('/clients/move/', { status, ids })
  } finally {
    await load()  // в т.ч. откат, если перенос не разрешён (например, «Отказ» без причины)
  }
}

function openNew(status) { currentId.value = null; defaults.value = { status }; modal.value = true }
function openClient(c) { currentId.value = c.id; modal.value = true }
function onSaved() { load() }

function initials(n = '') { return n.split(' ').map(s => s[0]).slice(0, 2).join('').toUpperCase() }
const shortDate = (s) => (s ? s.slice(8, 10) + '.' + s.slice(5, 7) : '')

// новые клиенты (например, добавленные через ИИ) появляются без перезагрузки
let timer = null
onMounted(async () => {
  const [ch, u] = await Promise.all([api.get('/clients/choices/'), api.get('/users/', { params: { role: 'admin' } })])
  statuses.value = ch.data.statuses
  sources.value = ch.data.sources
  admins.value = u.data
  await load()
  timer = setInterval(() => { if (!document.hidden && !modal.value && !dragging.value) load() }, 20000)
})
onUnmounted(() => clearInterval(timer))
</script>

<style scoped>
.crm { display: flex; flex-direction: column; gap: 16px; }
.summary { display: grid; grid-template-columns: repeat(4, 1fr); gap: 12px; }
.s-item { display: flex; flex-direction: column; gap: 4px; padding: 14px 18px; border-radius: 16px; background: var(--card); border: 1px solid var(--stroke); }
.s-item b { font-size: 22px; letter-spacing: -.02em; }
.s-item.hot { background: var(--warn-bg); border-color: transparent; color: var(--warn-fg); }
.toolbar { display: flex; gap: 10px; flex-wrap: wrap; align-items: center; }
.search { position: relative; flex: 1 1 240px; }
.search .icon { position: absolute; left: 13px; top: 50%; transform: translateY(-50%); color: var(--muted-2); }
.search .input { padding-left: 38px; }
.fsel { width: auto; flex: 0 1 200px; }
.segmented button { display: inline-flex; align-items: center; gap: 5px; }

.board { display: grid; grid-template-columns: repeat(6, minmax(230px, 1fr)); gap: 12px; overflow-x: auto; padding-bottom: 6px; align-items: start; }
.column { display: flex; flex-direction: column; min-height: 180px; max-height: calc(100vh - 300px); background: var(--card-2);
  border: 1px solid var(--stroke); border-radius: 18px; border-top: 3px solid var(--stc); }
.column.new { --stc: #64748b; } .column.contacted { --stc: #0ea5e9; } .column.meeting { --stc: #6366f1; }
.column.proposal { --stc: #d97706; } .column.won { --stc: #059669; } .column.lost { --stc: #dc2626; }
.col-head { display: flex; align-items: center; justify-content: space-between; padding: 10px 10px 4px 14px; }
.cdot { width: 9px; height: 9px; border-radius: 50%; background: var(--stc); display: inline-block; }
.count { font-size: 12px; color: var(--muted); background: var(--neutral-bg); border-radius: 99px; padding: 1px 8px; }
.col-sum { padding: 0 14px 6px; }
.col-body { flex: 1; display: flex; flex-direction: column; gap: 8px; padding: 4px 8px 10px; overflow-y: auto; min-height: 60px; }
.col-empty { padding: 18px 10px; text-align: center; border: 1.5px dashed var(--stroke-strong); border-radius: 12px; }
.ccard { display: flex; flex-direction: column; gap: 5px; padding: 11px 12px; border-radius: 13px; background: var(--card); border: 1px solid var(--stroke);
  cursor: grab; transition: border-color .2s, box-shadow .2s; }
.ccard:hover { border-color: var(--stroke-strong); box-shadow: var(--shadow); }
.c-name { font-size: 14px; line-height: 1.35; word-break: break-word; }
.c-foot { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; margin-top: 2px; }
:deep(.drag-ghost) { opacity: .35; }

.clickable { cursor: pointer; }
.ta-r { text-align: right; }
.bad { color: var(--bad-fg); font-weight: 600; }
.badge.st { color: #fff; }
.badge.st.new { background: #64748b; } .badge.st.contacted { background: #0ea5e9; } .badge.st.meeting { background: #6366f1; }
.badge.st.proposal { background: #d97706; } .badge.st.won { background: #059669; } .badge.st.lost { background: #dc2626; }

@media (max-width: 1100px) { .summary { grid-template-columns: 1fr 1fr; } }
@media (max-width: 900px) {
  .board { grid-template-columns: repeat(6, calc(100vw - 56px)); margin: 0 -16px; padding: 0 16px 6px; scroll-snap-type: x mandatory; scroll-padding: 0 16px; }
  .column { scroll-snap-align: start; max-height: none; }
  .col-body { overflow: visible; }
  .toolbar .btn.primary { flex: 1 1 100%; }
  .fsel { flex: 1 1 140px; }
}
</style>
