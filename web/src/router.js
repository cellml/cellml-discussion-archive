import { createRouter, createWebHashHistory } from 'vue-router'
import HomeView from './views/HomeView.vue'
import MonthView from './views/MonthView.vue'
import ThreadView from './views/ThreadView.vue'
import SearchView from './views/SearchView.vue'
import { loadIndex } from './data.js'

// Hash history keeps every URL on index.html, so the site works from any
// static host or sub-path (such as a GitHub Pages project site) unchanged.
const router = createRouter({
  history: createWebHashHistory(),
  routes: [
    { path: '/', name: 'home', component: HomeView },
    { path: '/month/:month', name: 'month', component: MonthView },
    { path: '/thread/:id', name: 'thread', component: ThreadView },
    {
      // Permalink for a single message: shown within its thread.
      path: '/message/:id',
      name: 'message',
      component: ThreadView,
      beforeEnter: async (to) => {
        const index = await loadIndex()
        const message = index.byId.get(to.params.id)
        if (!message) return { name: 'home' }
        return { name: 'thread', params: { id: message.thread }, query: { m: message.id } }
      },
    },
    { path: '/search', name: 'search', component: SearchView },
    { path: '/:pathMatch(.*)*', redirect: { name: 'home' } },
  ],
  scrollBehavior(to, from, saved) {
    return saved || { top: 0 }
  },
})

// Count a page view in GoatCounter on every navigation, including the first.
// The tracker ignores the #fragment that hash routing uses, so the route is
// sent as the path. The query string is left out of page views, so every
// search counts as a view of /#/search. GoatCounter skips localhost itself.
const COUNT_RETRIES = 20
function sendCount(data, attempt = 0) {
  const gc = window.goatcounter
  if (gc && gc.count) {
    gc.count(data)
  } else if (attempt < COUNT_RETRIES) {
    // count.js loads async and may not be ready for the first route yet.
    setTimeout(() => sendCount(data, attempt + 1), 250)
  }
}

// Search terms are recorded separately as GoatCounter events, normalised so
// the same search typed differently is counted together.
const MAX_TERM_LENGTH = 100
function searchTerm(route) {
  if (route.name !== 'search' || typeof route.query.q !== 'string') return ''
  return route.query.q.trim().toLowerCase().replace(/\s+/g, ' ').slice(0, MAX_TERM_LENGTH)
}

router.afterEach((to, from, failure) => {
  if (failure) return
  sendCount({ path: '/#' + to.path, title: document.title })
  // Count a search only when the terms change, not when the full-text
  // option is toggled on the same search.
  const term = searchTerm(to)
  if (term && term !== searchTerm(from)) {
    sendCount({ path: 'search: ' + term, title: 'Search: ' + term, event: true })
  }
})

export default router
