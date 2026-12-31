<script setup lang="ts">
import { nextTick, onMounted, onUnmounted } from 'vue'
import PaperCard from '../components/PaperCard.vue'
import {
  aiReady,
  cards,
  error,
  folders,
  hasMore,
  initSearchMeta,
  loadPage,
  loading,
  newSearch,
  notice,
  online,
  q,
  scrollY,
  searched,
  source,
  total,
  updateCard,
} from '../stores/search'

function onScroll() {
  scrollY.value = window.scrollY
  if (!searched.value || loading.value || !hasMore.value) return
  if (window.innerHeight + window.scrollY >= document.body.scrollHeight - 500) {
    loadPage(false)
  }
}

onMounted(async () => {
  window.addEventListener('scroll', onScroll, { passive: true })
  await initSearchMeta()
  // 从其它页面切回：恢复之前的结果与滚动位置，不重新搜索
  await nextTick()
  if (searched.value) window.scrollTo({ top: scrollY.value })
})

onUnmounted(() => {
  scrollY.value = window.scrollY
  window.removeEventListener('scroll', onScroll)
})
</script>

<template>
  <div class="page">
    <h1 class="page-title">搜索</h1>
    <form class="search-bar" @submit.prevent="newSearch">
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
      <input v-model="online" type="checkbox" @change="newSearch" />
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
.empty {
  margin-top: 24px;
}
.loading-more {
  text-align: center;
  padding: 20px 0 40px;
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
.error {
  color: var(--err);
}
</style>
