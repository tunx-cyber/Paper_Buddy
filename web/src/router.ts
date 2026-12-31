import { createRouter, createWebHistory } from 'vue-router'
import FeedView from './views/FeedView.vue'
import SearchView from './views/SearchView.vue'
import LibraryView from './views/LibraryView.vue'
import StatusView from './views/StatusView.vue'
import SettingsView from './views/SettingsView.vue'

export const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', name: 'feed', component: FeedView },
    { path: '/search', name: 'search', component: SearchView },
    { path: '/library', name: 'library', component: LibraryView },
    { path: '/status', name: 'status', component: StatusView },
    { path: '/settings', name: 'settings', component: SettingsView },
  ],
})
