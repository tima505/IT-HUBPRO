<template>
  <div class="card api-keys">
    <div class="row between wrap gap-8">
      <div>
        <div class="eyebrow">Интеграции</div>
        <h2 class="h2">API-ключи для ИИ</h2>
        <p class="muted small">По ключу ИИ-ассистент (ChatGPT, Claude и др.) ставит задачи сотрудникам, ведёт клиентов,
          создаёт, меняет и удаляет записи — с вашими правами администратора.</p>
      </div>
    </div>

    <!-- Новый ключ -->
    <form class="new-key" @submit.prevent="create">
      <input v-model="name" class="input" maxlength="100" placeholder="Название, например «ChatGPT»" />
      <label class="check ro">
        <input type="checkbox" v-model="readOnly" />
        <span class="box"><Icon name="check" :size="14" :stroke-width="3" /></span>
        <span class="small">Только чтение</span>
      </label>
      <button class="btn primary" :disabled="busy || !name.trim()"><Icon name="key" :size="16" /> Создать ключ</button>
    </form>

    <div v-if="fresh" class="fresh">
      <div class="row gap-8"><Icon name="alert" :size="16" /><b>Скопируйте ключ сейчас — больше он показан не будет.</b></div>
      <div class="key-row">
        <code class="key mono">{{ fresh.key }}</code>
        <button type="button" class="btn sm" @click="copy(fresh.key)">{{ copied ? 'Скопировано ✓' : 'Скопировать' }}</button>
      </div>
      <button type="button" class="btn ghost sm" @click="fresh = null">Я сохранил ключ</button>
    </div>

    <div v-if="error" class="badge red">{{ error }}</div>

    <!-- Список -->
    <div v-if="keys.length" class="keys">
      <div v-for="k in keys" :key="k.id" class="krow" :class="{ revoked: !k.active }">
        <span class="kico"><Icon name="key" :size="16" /></span>
        <div class="grow kmain">
          <b>{{ k.name }}</b>
          <span class="muted small mono">{{ k.prefix }}…</span>
          <span class="muted small">
            создан {{ fmt(k.created_at) }} · {{ k.last_used_at ? 'использован ' + fmt(k.last_used_at) : 'ещё не использовался' }}
          </span>
        </div>
        <span v-if="k.read_only" class="badge gray">чтение</span>
        <span v-if="!k.active" class="badge red">отозван</span>
        <button v-else type="button" class="btn danger sm" @click="revoke(k)">Отозвать</button>
      </div>
    </div>

    <!-- Как подключить -->
    <details class="howto">
      <summary><b>Как подключить ИИ</b></summary>
      <div class="howto-body">
        <div class="urls">
          <div><span class="muted small">Описание API для ИИ (кратко)</span>
            <div class="key-row"><code class="mono">{{ origin }}/api/schema/ai/</code>
              <button type="button" class="btn sm ghost" @click="copy(origin + '/api/schema/ai/')">копировать</button></div></div>
          <div><span class="muted small">Полное описание API</span>
            <div class="key-row"><code class="mono">{{ origin }}/api/schema/</code>
              <a class="btn sm ghost" :href="origin + '/api/docs/'" target="_blank" rel="noopener">документация</a></div></div>
        </div>
        <ol>
          <li><b>ChatGPT:</b> «Explore GPTs» → «Create» → вкладка «Configure» → «Create new action» →
            «Import from URL» и вставьте адрес краткого описания API.</li>
          <li>В «Authentication» выберите <b>API Key</b>, тип <b>Bearer</b>, вставьте ключ.</li>
          <li><b>Другие ИИ и автоматизации</b> (Claude, n8n, Make и т.п.): адрес API — <code>{{ origin }}/api/</code>,
            заголовок <code>Authorization: Bearer &lt;ключ&gt;</code>, описание — по ссылке выше.</li>
        </ol>
        <div class="muted small">Примеры просьб к ИИ:</div>
        <ul class="examples">
          <li>«Поставь Айдосу задачу „Сверстать главную“ на пятницу, приоритет высокий, по проекту Sauda»</li>
          <li>«Какие задачи просрочены? Перенеси их на завтра»</li>
          <li>«Добавь клиента ТОО Альфа, телефон +7 701 …, пришёл с сайта, позвонить в понедельник»</li>
          <li>«Переведи клиента Альфа в статус „Отправлено КП“ и запиши, что обсудили бюджет 800 000»</li>
        </ul>
      </div>
    </details>
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import api, { errorMessage } from '../api'
import Icon from './Icon.vue'

const keys = ref([])
const name = ref('')
const readOnly = ref(false)
const busy = ref(false)
const error = ref('')
const fresh = ref(null)
const copied = ref(false)
const origin = location.origin

const fmt = (v) => new Date(v).toLocaleString('ru-RU', { day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit' })

async function load() { keys.value = (await api.get('/api-keys/')).data }
async function create() {
  busy.value = true; error.value = ''
  try {
    const { data } = await api.post('/api-keys/', { name: name.value.trim(), read_only: readOnly.value }, { silentError: true })
    fresh.value = data
    copied.value = false
    name.value = ''; readOnly.value = false
    await load()
  } catch (e) { error.value = errorMessage(e) } finally { busy.value = false }
}
async function revoke(k) {
  if (!confirm(`Отозвать ключ «${k.name}»? Всё, что им пользуется, сразу перестанет работать.`)) return
  await api.delete(`/api-keys/${k.id}/`)
  await load()
}
async function copy(text) {
  try { await navigator.clipboard.writeText(text); copied.value = true } catch { /* нет доступа к буферу */ }
}
onMounted(load)
</script>

<style scoped>
.api-keys { display: flex; flex-direction: column; gap: 14px; max-width: 860px; }
.new-key { display: flex; gap: 10px; align-items: center; flex-wrap: wrap; }
.new-key .input { flex: 1 1 240px; }
.ro { flex-shrink: 0; }
.fresh { display: flex; flex-direction: column; gap: 10px; padding: 14px; border-radius: 14px; background: var(--warn-bg); }
.key-row { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; margin-top: 4px; }
.key { flex: 1; min-width: 0; padding: 9px 12px; border-radius: 10px; background: var(--card); border: 1px solid var(--stroke-strong);
  word-break: break-all; font-size: 13px; }
.keys { display: flex; flex-direction: column; gap: 6px; }
.krow { display: flex; align-items: center; gap: 12px; padding: 10px 12px; border-radius: 12px; background: var(--card-2); border: 1px solid var(--stroke); }
.krow.revoked { opacity: .55; }
.kmain { display: flex; flex-direction: column; min-width: 0; }
.kico { width: 34px; height: 34px; border-radius: 10px; display: grid; place-items: center; background: var(--info-bg); color: var(--brand); flex-shrink: 0; }
.howto { border-top: 1px solid var(--stroke); padding-top: 12px; }
.howto summary { cursor: pointer; }
.howto-body { display: flex; flex-direction: column; gap: 12px; margin-top: 12px; font-size: 14px; line-height: 1.55; }
.howto ol, .examples { margin: 0; padding-left: 20px; display: flex; flex-direction: column; gap: 6px; }
.urls { display: grid; gap: 10px; }
code { font-size: 13px; }
.urls code { padding: 6px 10px; border-radius: 8px; background: var(--card-2); border: 1px solid var(--stroke); word-break: break-all; }
</style>
