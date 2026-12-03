<script setup>
import { computed } from 'vue'
import { useRoute } from 'vue-router'
import { useIndex } from '../useIndex.js'
import { threadSummary } from '../data.js'
import { formatDate, formatMonth } from '../format.js'

const route = useRoute()
const { index } = useIndex()
const month = computed(() => route.params.month)
const view = computed(() => (route.query.view === 'date' ? 'date' : 'thread'))

const messages = computed(() => index.value.months.get(month.value) || [])

const threads = computed(() => {
  const seen = new Map()
  for (const message of messages.value) {
    if (!seen.has(message.thread)) {
      seen.set(message.thread, { ...threadSummary(index.value, message.thread), inMonth: 0 })
    }
    seen.get(message.thread).inMonth++
  }
  return [...seen.values()]
})

const months = computed(() => [...index.value.months.keys()])
const previous = computed(() => months.value[months.value.indexOf(month.value) - 1])
const next = computed(() => months.value[months.value.indexOf(month.value) + 1])
</script>

<template>
  <nav class="pager">
    <RouterLink v-if="previous" :to="`/month/${previous}`">← {{ formatMonth(previous) }}</RouterLink>
    <span v-else />
    <RouterLink v-if="next" :to="`/month/${next}`">{{ formatMonth(next) }} →</RouterLink>
  </nav>

  <h1>{{ formatMonth(month) }}</h1>
  <p v-if="!messages.length" class="muted">No messages this month.</p>
  <template v-else>
    <p class="muted">
      {{ messages.length }} messages in {{ threads.length }} threads ·
      <RouterLink v-if="view === 'date'" :to="{ query: {} }">by thread</RouterLink>
      <strong v-else>by thread</strong>
      ·
      <RouterLink v-if="view === 'thread'" :to="{ query: { view: 'date' } }">by date</RouterLink>
      <strong v-else>by date</strong>
    </p>

    <ul v-if="view === 'thread'" class="list">
      <li v-for="t in threads" :key="t.root.id">
        <RouterLink :to="`/thread/${t.root.id}`" class="subject">{{ t.root.subject }}</RouterLink>
        <div class="meta">
          {{ t.names.slice(0, 4).join(', ') }}<template v-if="t.names.length > 4"> and {{ t.names.length - 4 }} more</template>
          · {{ t.count }} {{ t.count === 1 ? 'message' : 'messages' }}<template v-if="t.inMonth !== t.count">
            ({{ t.inMonth }} this month)</template>
          · {{ formatDate(t.first.date) }}<template v-if="t.count > 1"> – {{ formatDate(t.last.date) }}</template>
        </div>
      </li>
    </ul>

    <ul v-else class="list">
      <li v-for="m in messages" :key="m.id">
        <RouterLink :to="`/message/${m.id}`" class="subject">{{ m.subject }}</RouterLink>
        <div class="meta">{{ m.name }} · {{ formatDate(m.date) }}</div>
      </li>
    </ul>
  </template>
</template>
