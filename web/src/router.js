import { createRouter, createWebHashHistory } from 'vue-router'
import HomeView from './views/HomeView.vue'
import MonthView from './views/MonthView.vue'
import ThreadView from './views/ThreadView.vue'
import SearchView from './views/SearchView.vue'
import { loadIndex } from './data.js'

// Hash history keeps every URL on index.html, so the site works from any
// static host or sub-path (such as a GitHub Pages project site) unchanged.
export default createRouter({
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
