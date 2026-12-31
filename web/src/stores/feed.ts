import { ref } from 'vue'
import { api, type Card, type Folder } from '../api'

/** 模块级状态：切换到其它页面再切回推送时保留已加载的列表与滚动位置 */
export const cards = ref<Card[]>([])
export const folders = ref<Folder[]>([])
export const aiReady = ref(false)
export const loading = ref(false)
export const message = ref('')
export const initialized = ref(false)
export const scrollTop = ref(0)

export async function initFeed() {
  if (initialized.value) return
  initialized.value = true
  try {
    const [st, fl] = await Promise.all([api.status(), api.folders()])
    aiReady.value = st.ai_ready
    folders.value = fl.folders
    if (st.papers === 0) message.value = '尚未抓取论文，请点击右上角「同步」按钮'
  } catch (e) {
    message.value = (e as Error).message
  }
}

export async function loadMore(n = 4) {
  if (loading.value) return
  loading.value = true
  try {
    const r = await api.feed(n)
    if (r.cards.length) cards.value.push(...r.cards)
    message.value = r.message
  } catch (e) {
    message.value = (e as Error).message
  } finally {
    loading.value = false
  }
}

export async function refreshFeed(n = 4) {
  if (loading.value) return
  loading.value = true
  try {
    const r = await api.feed(n)
    cards.value = r.cards
    message.value = r.message
    scrollTop.value = 0
  } catch (e) {
    message.value = (e as Error).message
  } finally {
    loading.value = false
  }
}

export function updateCard(card: Card) {
  const i = cards.value.findIndex((x) => x.id === card.id)
  if (i >= 0) cards.value[i] = card
}
