<script setup>
import { ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useIndex } from './useIndex.js'
import { formatDate } from './format.js'

const { index, error } = useIndex()
const route = useRoute()
const router = useRouter()
const query = ref('')

watch(
  () => route.query.q,
  (q) => (query.value = typeof q === 'string' ? q : ''),
  { immediate: true },
)

watch(index, (value) => {
  if (value?.title) document.title = value.title
})

function search() {
  const q = query.value.trim()
  if (q) router.push({ name: 'search', query: { ...route.query, q } })
}
</script>

<template>
  <header class="site-header">
    <div class="wrap header-inner">
      <RouterLink to="/" class="brand">{{ index?.title || 'cellml-discussion archive' }}</RouterLink>
      <form class="search" role="search" @submit.prevent="search">
        <input v-model="query" type="search" placeholder="Search subjects and authors" aria-label="Search" />
        <button type="submit">Search</button>
      </form>
    </div>
  </header>

  <main class="wrap">
    <div v-if="error" class="notice error">
      <h2>The archive data could not be loaded</h2>
      <p>{{ error.message }}</p>
      <p>
        The data is generated with <code>cellml-discussion-migrate site</code> and served next to
        this page in a <code>data/</code> folder. See the project README.
      </p>
    </div>
    <p v-else-if="!index" class="muted">Loading the archive…</p>
    <RouterView v-else :key="route.path" />
  </main>

  <footer class="site-footer">
    <div class="wrap muted">
      Archive of the cellml-discussion mailing list<template v-if="index">
        · {{ index.count.toLocaleString() }} messages · generated {{ formatDate(index.generated) }}</template>
      · Anonymous page views and search terms are counted with
      <a href="https://www.goatcounter.com/" rel="noopener">GoatCounter</a>
      (no cookies or personal data).
    </div>
  </footer>
</template>
