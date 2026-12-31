<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { api, type Status } from '../api'

const status = ref<Status | null>(null)
const info = ref<Record<string, unknown> | null>(null)
const message = ref('')

async function refresh() {
  status.value = await api.status()
}

async function sync() {
  await api.sync()
  message.value = '已开始同步，稍后自动刷新'
  setTimeout(refresh, 2000)
}

async function resetSeen() {
  await api.resetSeen()
  message.value = '已重置「已看」记录，推送将从头开始'
}

onMounted(async () => {
  await refresh()
  const r = await fetch('/api/settings')
  info.value = await r.json()
})
</script>

<template>
  <div class="page">
    <h1 class="page-title">状态与设置</h1>
    <p class="mono hint">配置在项目根目录 <code>.env</code> 中修改（修改后重启服务生效）。</p>

    <section v-if="status" class="panel">
      <div class="row">
        <span class="label">论文库</span>
        <span>{{ status.papers }} 篇</span>
      </div>
      <div class="row">
        <span class="label">最新论文日期</span>
        <span class="mono">{{ status.latest_published || '—' }}</span>
      </div>
      <div class="row">
        <span class="label">关注分类</span>
        <span class="mono">{{ status.categories.join(', ') }}</span>
      </div>
      <div class="row">
        <span class="label">抓取窗口</span>
        <span>{{ status.window_days }} 天</span>
      </div>
      <div class="row">
        <span class="label">AI</span>
        <span>{{ status.ai_ready ? `已配置（${status.llm_model}）` : '未配置 LLM_API_KEY' }}</span>
      </div>
      <div class="row">
        <span class="label">同步状态</span>
        <span class="mono">{{ status.sync.running ? '进行中' : '空闲' }} · {{ status.sync.message }}</span>
      </div>
      <div class="panel-actions">
        <button class="btn primary" @click="sync">立即同步</button>
        <button class="btn" @click="refresh">刷新状态</button>
        <button class="btn" @click="resetSeen">重置已看</button>
      </div>
      <p v-if="message" class="mono">{{ message }}</p>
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
code {
  font-family: var(--mono);
  background: var(--bg-soft);
  padding: 1px 5px;
  border-radius: 4px;
}
</style>
