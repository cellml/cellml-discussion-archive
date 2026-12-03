<script setup>
import { computed, ref, watch } from 'vue'
import { loadMessage } from '../data.js'
import { formatDateTime, formatSize, renderBody } from '../format.js'

const props = defineProps({
  summary: { type: Object, required: true },
  depth: { type: Number, default: 0 },
  focused: { type: Boolean, default: false },
  open: { type: Boolean, default: true },
})

const base = import.meta.env.BASE_URL
const expanded = ref(props.open)
const detail = ref(null)
const failed = ref(null)

watch(
  expanded,
  (isOpen) => {
    if (isOpen && !detail.value) {
      loadMessage(props.summary.id).then(
        (value) => (detail.value = value),
        (reason) => (failed.value = reason),
      )
    }
  },
  { immediate: true },
)

const body = computed(() => (detail.value ? renderBody(detail.value.body) : ''))

const bareSubject = (s = '') => s.replace(/^\s*((re|aw|sv|fwd?)\s*:\s*)+/i, '').trim().toLowerCase()
// Show a message's own subject only when it differs from the thread's.
const showSubject = computed(
  () => detail.value && bareSubject(detail.value.subject) !== bareSubject(props.summary.threadSubject),
)
</script>

<template>
  <article
    :id="`m-${summary.id}`"
    class="message"
    :class="{ focused }"
    :style="{ '--depth': Math.min(depth, 8) }"
  >
    <header class="message-head" @click="expanded = !expanded">
      <span class="toggle" aria-hidden="true">{{ expanded ? '▾' : '▸' }}</span>
      <span class="author">{{ detail?.author || summary.name }}</span>
      <time :datetime="summary.date" :title="detail?.dateText">{{ formatDateTime(summary.date) }}</time>
      <RouterLink :to="`/message/${summary.id}`" class="permalink" title="Link to this message" @click.stop>#</RouterLink>
    </header>
    <div v-if="expanded" class="message-body">
      <p v-if="failed" class="error">Could not load this message: {{ failed.message }}</p>
      <p v-else-if="!detail" class="muted">Loading…</p>
      <template v-else>
        <div v-if="showSubject" class="message-subject">{{ detail.subject }}</div>
        <pre class="body" v-html="body"></pre>
        <ul v-if="detail.attachments.length" class="attachments">
          <li v-for="a in detail.attachments" :key="a.path">
            📎 <a :href="`${base}${a.path}`" target="_blank" rel="noopener">{{ a.name }}</a>
            <span class="muted">{{ a.type }}, {{ formatSize(a.size) }}</span>
          </li>
        </ul>
      </template>
    </div>
  </article>
</template>
