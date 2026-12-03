<script setup>
import { computed, nextTick, watch } from 'vue'
import { useRoute } from 'vue-router'
import { useIndex } from '../useIndex.js'
import { threadSummary, threadTree } from '../data.js'
import { formatDate, formatMonth } from '../format.js'
import MessageCard from '../components/MessageCard.vue'

const route = useRoute()
const { index } = useIndex()

const summary = computed(() => threadSummary(index.value, route.params.id))
const tree = computed(() =>
  threadTree(index.value, route.params.id).map(({ message, depth }) => ({
    depth,
    message: { ...message, threadSubject: summary.value.root?.subject },
  })),
)
const focus = computed(() => route.query.m)
// Long threads open collapsed, except the first message and any linked one.
const startOpen = (i, id) => tree.value.length <= 12 || i === 0 || id === focus.value

// Scroll to a linked message, including when following a permalink to
// another message in the same thread (same path, different query).
watch(
  focus,
  async (id) => {
    if (!id) return
    await nextTick()
    document.getElementById(`m-${id}`)?.scrollIntoView({ block: 'start' })
  },
  { immediate: true },
)
</script>

<template>
  <p v-if="!summary.root" class="muted">Thread not found. <RouterLink to="/">Back to the archive</RouterLink></p>
  <template v-else>
    <nav class="crumbs">
      <RouterLink to="/">Archive</RouterLink> ›
      <RouterLink :to="`/month/${summary.root.month}`">{{ formatMonth(summary.root.month) }}</RouterLink>
    </nav>
    <h1>{{ summary.root.subject }}</h1>
    <p class="muted">
      {{ summary.count }} {{ summary.count === 1 ? 'message' : 'messages' }} ·
      {{ formatDate(summary.first.date) }}<template v-if="summary.count > 1"> – {{ formatDate(summary.last.date) }}</template>
      · {{ summary.names.join(', ') }}
    </p>
    <MessageCard
      v-for="(entry, i) in tree"
      :key="entry.message.id"
      :summary="entry.message"
      :depth="entry.depth"
      :focused="entry.message.id === focus"
      :open="startOpen(i, entry.message.id)"
    />
  </template>
</template>
