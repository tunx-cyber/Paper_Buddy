import { ref } from 'vue'
import { api, type Card, type Folder } from '../api'

export const PAGE_SIZE = 20

/** 搜索页模块级状态：切换页面后再回来，保留关键词、结果与滚动位置 */
export const q = ref('')
export const queried = ref('')
export const cards = ref<Card[]>([])
export const total = ref(0)
export const hasMore = ref(false)
export const online = ref(true)
export const searched = ref(false)
export const loading = ref(false)
export const error = ref('')
export const notice = ref('')
export const source = ref('local')
export const scrollY = ref(0)

export const folders = ref<Folder[]>([])
export const aiReady = ref(false)
let metaLoaded = false

export async function initSearchMeta(force = false) {
  if (metaLoaded && !force) return
  metaLoaded = true
  try {
    const [st, fl] = await Promise.all([api.status(), api.folders()])
    aiReady.value = st.ai_ready
    folders.value = fl.folders
  } catch {
    /* ignore */
  }
}

export async function loadPage(reset = false) {
  if (loading.value) return
  if (!reset && !hasMore.value && searched.value) return
  const query = q.value.trim()
  if (!query) return
  loading.value = true
  error.value = ''
  try {
    const offset = reset ? 0 : cards.value.length
    const r = await api.search(query, PAGE_SIZE, offset, online.value)
    if (reset) cards.value = r.cards
    else cards.value.push(...r.cards)
    total.value = r.total
    hasMore.value = r.has_more
    queried.value = query
    source.value = r.source
    notice.value = r.notice || ''
    searched.value = true
    if (reset) scrollY.value = 0
  } catch (e) {
    error.value = (e as Error).message
  } finally {
    loading.value = false
  }
}

export function newSearch() {
  cards.value = []
  searched.value = false
  hasMore.value = true
  scrollY.value = 0
  notice.value = ''
  loadPage(true)
}

export function updateCard(card: Card) {
  const i = cards.value.findIndex((x) => x.id === card.id)
  if (i >= 0) cards.value[i] = card
}
