<script setup>
import { computed, ref, shallowRef, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useIndex } from '../useIndex.js'
import { loadSearchText } from '../data.js'
import { formatDate } from '../format.js'

const PAGE = 100

const route = useRoute()
const router = useRouter()
const { index } = useIndex()

const q = computed(() => (typeof route.query.q === 'string' ? route.query.q.trim() : ''))
const fullText = computed(() => route.query.full === '1')
const terms = computed(() => q.value.toLowerCase().split(/\s+/).filter(Boolean))

const texts = shallowRef(null)
const loadingText = ref(false)
const shown = ref(PAGE)

watch(
  fullText,
  async (enabled) => {
    if (enabled && !texts.value) {
      loadingText.value = true
      texts.value = await loadSearchText()
      loadingText.value = false
    }
  },
  { immediate: true },
)
watch([q, fullText], () => (shown.value = PAGE))

const results = computed(() => {
  if (!terms.value.length) return []
  const useText = fullText.value && texts.value
  return index.value.messages.filter((m) => {
    const haystack = `${m.subject} ${m.name}`.toLowerCase() + (useText ? ` ${texts.value.get(m.id) || ''}` : '')
    return terms.value.every((term) => haystack.includes(term))
  })
})

function setFullText(event) {
  const query = { ...route.query }
  if (event.target.checked) query.full = '1'
  else delete query.full
  router.replace({ query })
}

function snippet(id) {
  const text = texts.value?.get(id)
  if (!fullText.value || !text) return ''
  const at = Math.min(...terms.value.map((t) => text.indexOf(t)).filter((i) => i >= 0))
  if (!Number.isFinite(at)) return ''
  const start = Math.max(0, at - 60)
  return (start ? '…' : '') + text.slice(start, at + 140) + '…'
}
</script>

<template>
  <h1>Search</h1>
  <label class="checkbox">
    <input type="checkbox" :checked="fullText" @change="setFullText" />
    Also search message text <span class="muted">(downloads the full-text index the first time)</span>
  </label>
  <p v-if="!terms.length" class="muted">Type words to search for in the box at the top of the page.</p>
  <p v-else-if="loadingText" class="muted">Loading the full-text index…</p>
  <template v-else>
    <p class="muted">
      {{ results.length.toLocaleString() }} {{ results.length === 1 ? 'message matches' : 'messages match' }}
      “{{ q }}”<template v-if="!fullText"> in subjects and authors</template>.
    </p>
    <ul class="list">
      <li v-for="m in results.slice(0, shown)" :key="m.id">
        <RouterLink :to="`/message/${m.id}`" class="subject">{{ m.subject }}</RouterLink>
        <div class="meta">{{ m.name }} · {{ formatDate(m.date) }}</div>
        <div v-if="snippet(m.id)" class="snippet">{{ snippet(m.id) }}</div>
      </li>
    </ul>
    <button v-if="results.length > shown" class="more" @click="shown += PAGE">Show more</button>
  </template>
</template>
