<template>
  <Modal :model-value="modelValue" @update:model-value="close" wide
         :eyebrow="isNew ? 'CRM · новый клиент' : 'CRM · ' + (client?.status_display || '')"
         :title="isNew ? 'Новый клиент' : (client?.name || '')">
    <div class="cm">
      <div v-if="isNew && draft.restoredAt.value" class="draft-bar small">
        <Icon name="edit" :size="14" /> <span class="grow">Черновик восстановлен ({{ draftAge(draft.restoredAt.value) }})</span>
        <button type="button" class="btn ghost sm" @click="resetDraft">Очистить</button>
      </div>

      <div class="cm-grid">
        <!-- Данные -->
        <form class="cm-form" @submit.prevent="save">
          <div class="field"><label>Клиент / компания *</label><input v-model="form.name" class="input" maxlength="200" placeholder="ТОО «Альфа» или ФИО" /></div>
          <div class="grid-2">
            <div class="field"><label>Контактное лицо</label><input v-model="form.contact_person" class="input" maxlength="150" /></div>
            <div class="field"><label>Телефон</label><input v-model="form.phone" class="input" type="tel" inputmode="tel" maxlength="30" placeholder="+7 7__ ___ __ __" /></div>
            <div class="field"><label>E-mail</label><input v-model="form.email" class="input" type="email" maxlength="254" /></div>
            <div class="field"><label>Мессенджер</label><input v-model="form.messenger" class="input" maxlength="100" placeholder="@telegram / WhatsApp" /></div>
          </div>
          <div class="field">
            <label>Статус</label>
            <div class="statuses">
              <button v-for="s in statuses" :key="s.value" type="button" class="st" :class="[s.value, { on: form.status === s.value }]"
                      @click="form.status = s.value">{{ s.label }}</button>
            </div>
          </div>
          <div v-if="form.status === 'lost'" class="field"><label>Причина отказа *</label><input v-model="form.lost_reason" class="input" maxlength="255" placeholder="Дорого, выбрали других…" /></div>
          <div class="grid-2">
            <div class="field">
              <label>Откуда пришёл</label>
              <select v-model="form.source" class="select input"><option v-for="s in sources" :key="s.value" :value="s.value">{{ s.label }}</option></select>
            </div>
            <div class="field">
              <label>Ответственный</label>
              <select v-model="form.responsible" class="select input">
                <option :value="null">— не назначен —</option>
                <option v-for="u in admins" :key="u.id" :value="u.id">{{ u.full_name || u.username }}</option>
              </select>
            </div>
            <div class="field"><label>Ожидаемый бюджет</label><MoneyInput v-model="form.budget" placeholder="500 000" /></div>
            <div class="field"><label>Следующий контакт</label><input v-model="form.next_contact" type="date" class="input" /></div>
          </div>
          <div class="field"><label>Заметка</label><textarea v-model="form.note" class="input" rows="3" placeholder="Что хочет клиент, договорённости…"></textarea></div>

          <div v-if="error" class="badge red err">{{ error }}</div>
          <div class="actions">
            <button v-if="!isNew" type="button" class="btn danger" @click="remove"><Icon name="trash" :size="15" /> Удалить</button>
            <div class="grow"></div>
            <button type="button" class="btn ghost" @click="close">Закрыть</button>
            <button class="btn primary" :disabled="busy || !form.name.trim()">
              <span v-if="busy" class="spinner"></span><template v-else><Icon name="check" :size="16" /> {{ isNew ? 'Добавить' : 'Сохранить' }}</template>
            </button>
          </div>
        </form>

        <!-- История и проекты -->
        <aside v-if="!isNew && client" class="cm-side">
          <div class="note-form">
            <div class="segmented kinds">
              <button v-for="k in KINDS" :key="k.v" type="button" :class="{ active: note.kind === k.v }" @click="note.kind = k.v">
                <Icon :name="k.icon" :size="14" /> {{ k.label }}
              </button>
            </div>
            <textarea v-model="note.text" class="input" rows="2" placeholder="Что обсудили…"></textarea>
            <div class="row gap-8 wrap">
              <label class="muted small">Следующий контакт</label>
              <input v-model="note.next_contact" type="date" class="input nc" />
              <button type="button" class="btn sm primary" :disabled="!note.text.trim() || noteBusy" @click="addNote">Записать</button>
            </div>
          </div>

          <div class="hist-title">История</div>
          <ol class="timeline">
            <li v-for="a in client.activities" :key="a.id" class="tl" :class="a.kind">
              <span class="tl-ico"><Icon :name="kindIcon[a.kind] || 'message'" :size="13" /></span>
              <div class="tl-body">
                <div class="row between gap-8">
                  <b class="small">
                    <template v-if="a.kind === 'status'">{{ a.old_status_display }} → {{ a.new_status_display }}</template>
                    <template v-else>{{ a.kind_display }}</template>
                  </b>
                  <span class="muted small">{{ fmt(a.created_at) }}</span>
                </div>
                <div v-if="a.text" class="small tl-text">{{ a.text }}</div>
                <div v-if="a.author_name" class="muted small">{{ a.author_name }}</div>
              </div>
            </li>
          </ol>

          <template v-if="client.projects.length">
            <div class="hist-title">Проекты</div>
            <router-link v-for="p in client.projects" :key="p.id" :to="`/projects/${p.id}`" class="proj" @click="close">
              <span class="grow ellipsis"><b>{{ p.name }}</b> <span class="muted small">· {{ p.status_display }}</span></span>
              <span v-if="Number(p.debt) > 0" class="badge red">долг {{ money(p.debt) }}</span>
              <span v-else class="mono small">{{ money(p.price) }}</span>
            </router-link>
          </template>
        </aside>
      </div>
    </div>
  </Modal>
</template>

<script setup>
import { ref, reactive, computed, watch } from 'vue'
import api, { money, errorMessage } from '../api'
import { useDraft, draftAge } from '../composables/useDraft'
import Modal from './Modal.vue'
import Icon from './Icon.vue'
import MoneyInput from './MoneyInput.vue'

const props = defineProps({
  modelValue: Boolean,
  clientId: { type: Number, default: null },     // null — новый клиент
  defaults: { type: Object, default: () => ({}) },
  statuses: { type: Array, required: true },
  sources: { type: Array, required: true },
  admins: { type: Array, default: () => [] },
})
const emit = defineEmits(['update:modelValue', 'saved', 'deleted'])

const KINDS = [{ v: 'note', label: 'Заметка', icon: 'message' }, { v: 'call', label: 'Звонок', icon: 'phone' },
  { v: 'meeting', label: 'Встреча', icon: 'users' }]
const kindIcon = { note: 'message', call: 'phone', meeting: 'users', status: 'arrow-right', created: 'plus' }

const blank = () => ({ name: '', contact_person: '', phone: '', email: '', messenger: '', source: 'other', status: 'new',
  responsible: null, budget: null, next_contact: '', lost_reason: '', note: '' })
const form = reactive(blank())
const client = ref(null)
const isNew = computed(() => !props.clientId)
const busy = ref(false)
const error = ref('')
// черновик пишется только для нового клиента
const draft = useDraft('client:new', form, { when: () => isNew.value })

const note = reactive({ kind: 'note', text: '', next_contact: '' })
const noteBusy = ref(false)

watch(() => props.modelValue, async (open) => {
  if (!open) return
  error.value = ''
  Object.assign(note, { kind: 'note', text: '', next_contact: '' })
  if (isNew.value) {
    client.value = null
    Object.assign(form, blank(), props.defaults)
    draft.restore()
  } else {
    client.value = (await api.get(`/clients/${props.clientId}/`)).data
    fill(client.value)
  }
})

function fill(c) {
  Object.assign(form, {
    name: c.name, contact_person: c.contact_person, phone: c.phone, email: c.email, messenger: c.messenger,
    source: c.source, status: c.status, responsible: c.responsible, budget: c.budget ? Number(c.budget) : null,
    next_contact: c.next_contact || '', lost_reason: c.lost_reason, note: c.note,
  })
}
function close() { emit('update:modelValue', false) }
function resetDraft() { draft.clear(); Object.assign(form, blank(), props.defaults) }

async function save() {
  busy.value = true; error.value = ''
  const payload = { ...form, name: form.name.trim(), next_contact: form.next_contact || null }
  try {
    const { data } = isNew.value
      ? await api.post('/clients/', payload, { silentError: true })
      : await api.patch(`/clients/${props.clientId}/`, payload, { silentError: true })
    if (isNew.value) draft.clear()
    emit('saved', data)
    close()
  } catch (e) { error.value = errorMessage(e) } finally { busy.value = false }
}
async function addNote() {
  noteBusy.value = true
  try {
    const body = { kind: note.kind, text: note.text.trim(), ...(note.next_contact && { next_contact: note.next_contact }) }
    client.value = (await api.post(`/clients/${props.clientId}/notes/`, body)).data
    form.next_contact = client.value.next_contact || ''
    Object.assign(note, { kind: 'note', text: '', next_contact: '' })
    emit('saved', client.value, { keepOpen: true })
  } finally { noteBusy.value = false }
}
async function remove() {
  if (!confirm(`Удалить клиента «${client.value.name}»? Его проекты останутся, но отвяжутся от карточки.`)) return
  await api.delete(`/clients/${props.clientId}/`)
  emit('deleted', props.clientId)
  close()
}
const fmt = (v) => new Date(v).toLocaleString('ru-RU', { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' })
</script>

<style scoped>
.cm { display: flex; flex-direction: column; gap: 12px; }
.draft-bar { display: flex; align-items: center; gap: 8px; padding: 8px 10px; border-radius: 12px; background: var(--info-bg); }
.cm-grid { display: grid; grid-template-columns: 1.1fr 1fr; gap: 20px; align-items: start; }
.cm-form { display: flex; flex-direction: column; gap: 12px; }
.statuses { display: flex; flex-wrap: wrap; gap: 6px; }
.st { border: 1px solid var(--stroke); background: var(--card-2); color: var(--muted); font: 600 12.5px var(--font);
  padding: 6px 11px; border-radius: 99px; cursor: pointer; transition: all .2s; }
.st.on { color: #fff; border-color: transparent; background: var(--stc, var(--brand)); }
.st.new { --stc: #64748b; } .st.contacted { --stc: #0ea5e9; } .st.meeting { --stc: #6366f1; }
.st.proposal { --stc: #d97706; } .st.won { --stc: #059669; } .st.lost { --stc: #dc2626; }
.err { white-space: normal; }
.actions { display: flex; align-items: center; gap: 8px; padding-top: 12px; border-top: 1px solid var(--stroke); }
.cm-side { display: flex; flex-direction: column; gap: 10px; min-width: 0; }
.note-form { display: flex; flex-direction: column; gap: 8px; padding: 12px; border-radius: 14px; background: var(--card-2); border: 1px solid var(--stroke); }
.kinds { width: 100%; }
.kinds button { flex: 1; display: inline-flex; align-items: center; justify-content: center; gap: 5px; }
.nc { width: 150px; padding: 6px 10px; }
.hist-title { font-weight: 700; font-size: 14px; margin-top: 4px; }
.timeline { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 8px; max-height: 360px; overflow-y: auto; }
.tl { display: flex; gap: 10px; }
.tl-ico { width: 26px; height: 26px; border-radius: 8px; display: grid; place-items: center; flex-shrink: 0; background: var(--neutral-bg); color: var(--muted); }
.tl.status .tl-ico { background: var(--info-bg); color: var(--info-fg); }
.tl.call .tl-ico { background: var(--ok-bg); color: var(--ok-fg); }
.tl-body { flex: 1; min-width: 0; padding: 8px 10px; border-radius: 10px; background: var(--card-2); border: 1px solid var(--stroke); }
.tl-text { white-space: pre-wrap; word-break: break-word; margin-top: 2px; }
.proj { display: flex; align-items: center; gap: 8px; padding: 8px 10px; border-radius: 10px; background: var(--card-2); border: 1px solid var(--stroke); }
.proj:hover { border-color: var(--brand); }
@media (max-width: 900px) { .cm-grid { grid-template-columns: 1fr; } }
</style>
