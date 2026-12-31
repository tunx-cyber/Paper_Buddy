<script setup lang="ts">
import { onMounted, onUnmounted, ref } from 'vue'
import PaperCard from '../components/PaperCard.vue'
import { api, type Card, type Folder } from '../api'

const PAGE_SIZE = 20

const q = ref('')
const queried = ref('')
const cards = ref<Card[]>([])
const total = ref(0)
const hasMore = ref(false)
const folders = ref<Folder[]>([])
const searched = ref(false)
const loading = ref(false)
const error = ref('')
const aiReady = ref(false)
const online = ref(true)
const notice = ref('')
const source = ref('local')

async function loadPage(reset = false) {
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
  } catch (e) {
    error.value = (e as Error).message
  } finally {
    loading.value = false
  }
}

function doSearch() {
  cards.value = []
  searched.value = false
  hasMore.value = true
  loadPage(true)
}

function onScroll() {
  if (!searched.value || loading.value || !hasMore.value) return
  if (window.innerHeight + window.scrollY >= document.body.scrollHeight - 500) {
    loadPage(false)
  }
}

function updateCard(card: Card) {
  const i = cards.value.findIndex((x) => x.id === card.id)
  if (i >= 0) cards.value[i] = card
}

onMounted(async () => {
  window.addEventListener('scroll', onScroll, { passive: true })
  const [st, fl] = await Promise.all([api.status(), api.folders()])
  aiReady.value = st.ai_ready
  folders.value = fl.folders
})

onUnmounted(() => {
  window.removeEventListener('scroll', onScroll)
})
</script>

<template>
  <div class="page">
    <h1 class="page-title">搜索</h1>
    <form class="search-bar" @submit.prevent="doSearch">
      <input
        v-model="q"
        type="search"
        placeholder="搜索标题、摘要、作者…"
        autofocus
      />
      <button class="btn primary" type="submit" :disabled="loading">
        {{ loading && !cards.length ? '搜索中…' : '搜索' }}
      </button>
    </form>
    <label class="online-toggle">
      <input v-model="online" type="checkbox" @change="doSearch" />
      在线搜索 arXiv + 顶会顶刊（ICLR / NeurIPS / ICML / ACL …）；关闭则只搜个人库
    </label>
    <p v-if="notice" class="mono notice">{{ notice }}</p>
    <p v-if="error" class="error">{{ error }}</p>
    <p v-if="searched && !loading && !cards.length" class="mono empty">没有找到相关论文</p>
    <p v-if="searched && cards.length" class="mono summary">
      {{ source === 'online' ? '在线搜索' : '个人库搜索' }} · 共 {{ total }} 篇，已加载
      {{ cards.length }} 篇
    </p>
    <PaperCard
      v-for="c in cards"
      :key="c.id"
      :card="c"
      :folders="folders"
      :ai-ready="aiReady"
      @changed="updateCard"
    />
    <p v-if="searched && loading && cards.length" class="mono loading-more">&gt; 加载中…</p>
    <p v-else-if="searched && !hasMore && cards.length" class="mono loading-more">— 已到底 —</p>
  </div>
</template>

<style scoped>
.page-title {
  font-family: var(--serif);
  font-weight: 500;
  font-size: 32px;
  margin: 0 0 18px;
}
.search-bar {
  display: flex;
  gap: 10px;
  margin-bottom: 16px;
}
.search-bar input {
  flex: 1;
  font-family: var(--sans);
  font-size: 15px;
  padding: 10px 16px;
  border-radius: 999px;
  border: 1px solid var(--line-strong);
  background: var(--bg-card);
  outline: none;
}
.search-bar input:focus {
  border-color: var(--accent);
}
.summary {
  margin: 0 0 16px;
}
.online-toggle {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 13px;
  color: var(--ink-3);
  margin-bottom: 14px;
  cursor: pointer;
}
.online-toggle input {
  accent-color: var(--accent);
}
.notice {
  color: var(--warn);
}
.empty {
  margin-top: 24px;
}
.loading-more {
  text-align: center;
  padding: 20px 0 40px;
}
.error {
  color: var(--err);
}
</style>
