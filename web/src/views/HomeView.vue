<script setup>
import { computed } from 'vue'
import { useIndex } from '../useIndex.js'
import { formatDate, monthName } from '../format.js'

const { index } = useIndex()

const years = computed(() => {
  const byYear = new Map()
  for (const [month, messages] of index.value.months) {
    const [year, m] = month.split('-')
    if (!byYear.has(year)) byYear.set(year, { year, total: 0, months: Array(12).fill(0) })
    const entry = byYear.get(year)
    entry.months[Number(m) - 1] = messages.length
    entry.total += messages.length
  }
  return [...byYear.values()].sort((a, b) => b.year.localeCompare(a.year))
})

const stats = computed(() => {
  const messages = index.value.messages
  return {
    count: messages.length,
    threads: index.value.threads.size,
    authors: new Set(messages.map((m) => m.name)).size,
    first: messages[0]?.date,
    last: messages[messages.length - 1]?.date,
  }
})

const max = computed(() => Math.max(...years.value.flatMap((y) => y.months)))
const shade = (count) => (count ? 0.15 + 0.85 * Math.sqrt(count / max.value) : 0)
</script>

<template>
  <section class="intro">
    <h1>{{ index.title }}</h1>
    <p class="muted">
      {{ stats.count.toLocaleString() }} messages in {{ stats.threads.toLocaleString() }} threads from
      {{ stats.authors }} people, {{ formatDate(stats.first) }} – {{ formatDate(stats.last) }}.
    </p>
  </section>

  <table class="calendar">
    <thead>
      <tr>
        <th scope="col">Year</th>
        <th v-for="m in 12" :key="m" scope="col">{{ monthName(m) }}</th>
        <th scope="col" class="num">Total</th>
      </tr>
    </thead>
    <tbody>
      <tr v-for="y in years" :key="y.year">
        <th scope="row">{{ y.year }}</th>
        <td v-for="(count, i) in y.months" :key="i">
          <RouterLink
            v-if="count"
            :to="`/month/${y.year}-${String(i + 1).padStart(2, '0')}`"
            class="cell"
            :style="{ '--shade': shade(count) }"
            :title="`${count} messages`"
            >{{ count }}</RouterLink
          >
        </td>
        <td class="num">{{ y.total }}</td>
      </tr>
    </tbody>
  </table>
</template>
