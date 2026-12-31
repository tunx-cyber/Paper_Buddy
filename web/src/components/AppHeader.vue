<script setup lang="ts">
import { onMounted, onUnmounted, ref } from 'vue'
import { api } from '../api'

const papers = ref(0)
const syncing = ref(false)
let timer: number | null = null

async function refresh() {
  try {
    const st = await api.status()
    papers.value = st.papers
    syncing.value = st.sync.running
  } catch {
    /* ignore */
  }
}

async function sync() {
  if (syncing.value) return
  syncing.value = true
  try {
    await api.sync()
    // 轮询直到抓取结束；不刷新页面，推送流由用户点「刷新」获取新论文
    for (let i = 0; i < 300; i++) {
      await new Promise((r) => setTimeout(r, 2000))
      const st = await api.status()
      papers.value = st.papers
      if (!st.sync.running) break
    }
  } catch {
    /* ignore */
  } finally {
    syncing.value = false
    refresh()
  }
}

onMounted(() => {
  refresh()
  timer = window.setInterval(refresh, 10000)
})

onUnmounted(() => {
  if (timer !== null) clearInterval(timer)
})
</script>

<template>
  <header class="topbar">
    <router-link to="/" class="brand">
      <span class="brand-mark">&gt;_</span>
      Paper Buddy
    </router-link>
    <nav class="nav">
      <router-link to="/">推送</router-link>
      <router-link to="/search">搜索</router-link>
      <router-link to="/library">库</router-link>
      <router-link to="/status">状态</router-link>
    </nav>
    <div class="right">
      <span class="mono">{{ papers }} 篇</span>
      <button class="btn" :disabled="syncing" @click="sync">
        {{ syncing ? '同步中…' : '同步' }}
      </button>
    </div>
  </header>
</template>

<style scoped>
.topbar {
  height: 56px;
  display: flex;
  align-items: center;
  gap: 28px;
  padding: 0 24px;
  border-bottom: 1px solid var(--line);
  background: var(--bg);
  position: sticky;
  top: 0;
  z-index: 50;
}
.brand {
  font-family: var(--serif);
  font-size: 20px;
  font-weight: 500;
  color: var(--ink);
  display: flex;
  align-items: center;
  gap: 8px;
}
.brand:hover {
  text-decoration: none;
}
.brand-mark {
  font-family: var(--mono);
  font-size: 14px;
  color: var(--accent);
}
.nav {
  display: flex;
  gap: 4px;
}
.nav a {
  color: var(--ink-2);
  padding: 6px 12px;
  border-radius: 8px;
  font-size: 14px;
}
.nav a:hover {
  background: var(--bg-soft);
  text-decoration: none;
}
.nav a.router-link-active {
  background: var(--accent-soft);
  color: var(--accent-hover);
  font-weight: 500;
}
.right {
  margin-left: auto;
  display: flex;
  align-items: center;
  gap: 12px;
}
</style>
