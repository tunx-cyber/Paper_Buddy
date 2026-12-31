<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { api, type Status } from '../api'

const status = ref<Status | null>(null)
const info = ref<Record<string, unknown> | null>(null)

async function refresh() {
  status.value = await api.status()
  info.value = await api.settings()
}

onMounted(refresh)
</script>

<template>
  <div class="page">
    <h1 class="page-title">状态</h1>
    <p class="mono hint">
      论文在线获取，本地只保存你关心过的论文（喜欢 / 收藏 / 文件夹 / 笔记 / AI 结果）。
      配置请到「设置」页修改。
    </p>

    <section v-if="status" class="panel">
      <div class="row">
        <span class="label">本地库</span>
        <span>{{ status.papers }} 篇</span>
      </div>
      <div class="row">
        <span class="label">arXiv 分类</span>
        <span class="mono">{{ status.categories.join(', ') }}</span>
      </div>
      <div class="row">
        <span class="label">顶会顶刊</span>
        <span class="mono">{{ status.venues.join(', ') }}</span>
      </div>
      <div class="row">
        <span class="label">arXiv 推送窗口</span>
        <span>{{ status.feed_window_days }} 天</span>
      </div>
      <div class="row">
        <span class="label">在线源缓存</span>
        <span>{{ status.cache_size }} 条</span>
      </div>
      <div class="row">
        <span class="label">AI</span>
        <span>{{ status.ai_ready ? `已配置（${status.llm_model}）` : '未配置 API Key（去「设置」填写）' }}</span>
      </div>
      <div class="row">
        <span class="label">运行模式</span>
        <span>{{ status.desktop ? '桌面应用' : '浏览器' }}</span>
      </div>
      <div class="panel-actions">
        <button class="btn" @click="refresh">刷新状态</button>
      </div>
    </section>

    <section v-if="info" class="panel">
      <div v-for="(v, k) in info" :key="k" class="row">
        <span class="label mono">{{ k }}</span>
        <span class="mono">{{ Array.isArray(v) ? v.join(', ') : String(v) }}</span>
      </div>
    </section>
  </div>
</template>

<style scoped>
.page-title {
  font-family: var(--serif);
  font-weight: 500;
  font-size: 32px;
  margin: 0 0 8px;
}
.hint {
  margin-bottom: 20px;
  line-height: 1.7;
}
.panel {
  background: var(--bg-card);
  border: 1px solid var(--line);
  border-radius: var(--radius);
  padding: 18px 22px;
  margin-bottom: 18px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.row {
  display: flex;
  gap: 16px;
  font-size: 14px;
}
.label {
  width: 140px;
  flex-shrink: 0;
  color: var(--ink-3);
}
.panel-actions {
  display: flex;
  gap: 8px;
  margin-top: 10px;
}
</style>
