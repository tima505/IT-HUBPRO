<template>
  <div v-if="pushState !== 'loading' && pushState !== 'server-off'" class="push" :class="[pushState, { compact }]">
    <span class="p-ico"><Icon :name="pushState === 'on' ? 'bell' : 'smartphone'" :size="16" /></span>
    <div class="grow p-text">
      <b class="small">{{ pushState === 'on' ? 'Уведомления на телефоне' : 'Push о новых задачах' }}</b>
      <span class="muted small">{{ hint }}</span>
      <span v-if="pushError" class="small err">{{ pushError }}</span>
    </div>
    <template v-if="pushState === 'off'">
      <button type="button" class="btn sm primary" :disabled="pushBusy" @click="enablePush">Включить</button>
    </template>
    <template v-else-if="pushState === 'on'">
      <button v-if="!compact" type="button" class="btn sm ghost" @click="test">{{ tested ? 'Отправлено ✓' : 'Проверить' }}</button>
      <button type="button" class="btn sm ghost" :disabled="pushBusy" @click="disablePush">Выключить</button>
    </template>
    <button v-else-if="pushState === 'ios-install' && canInstall" type="button" class="btn sm" @click="installApp">Как установить</button>
    <button v-if="dismissible && pushState !== 'on'" type="button" class="btn ghost sm icon-btn" title="Скрыть" @click="$emit('dismiss')"><Icon name="close" :size="14" /></button>
  </div>
</template>

<script setup>
import { ref, computed, onMounted } from 'vue'
import Icon from './Icon.vue'
import { pushState, pushBusy, pushError, refreshPushState, enablePush, disablePush, sendTestPush } from '../push'
import { canInstall, installApp } from '../pwa'

defineProps({ compact: Boolean, dismissible: Boolean })
defineEmits(['dismiss'])

const tested = ref(false)
const hint = computed(() => ({
  off: 'Новая задача, изменения и дедлайны придут, даже если приложение закрыто',
  on: 'Новые задачи, изменения и дедлайны приходят на это устройство',
  denied: 'Разрешите уведомления для сайта в настройках браузера или телефона',
  'ios-install': 'Добавьте приложение на экран «Домой» через Safari и включите уведомления в нём',
  unsupported: 'Откройте сайт в Chrome, Safari (установленное приложение) или Edge',
}[pushState.value]))

async function test() {
  await sendTestPush()
  tested.value = true
  setTimeout(() => { tested.value = false }, 4000)
}
onMounted(() => { if (pushState.value === 'loading') refreshPushState() })
</script>

<style scoped>
.push { display: flex; align-items: center; gap: 10px; padding: 10px 12px; border-radius: 14px; background: var(--info-bg); border: 1px solid transparent; }
.push.on { background: var(--ok-bg); }
.push.denied, .push.unsupported, .push.ios-install { background: var(--card-2); border-color: var(--stroke); }
.p-ico { width: 32px; height: 32px; border-radius: 10px; display: grid; place-items: center; background: var(--card); color: var(--brand); flex-shrink: 0; }
.push.on .p-ico { color: var(--ok-fg); }
.p-text { display: flex; flex-direction: column; min-width: 0; line-height: 1.35; }
.err { color: var(--bad-fg); }
.compact { padding: 8px 10px; }
@media (max-width: 520px) {
  .push { flex-wrap: wrap; }
  .p-text { flex: 1 1 calc(100% - 90px); }          /* текст во всю ширину, кнопки — строкой ниже */
  .push .btn.sm:not(.icon-btn) { flex: 1; order: 3; }
}
</style>
