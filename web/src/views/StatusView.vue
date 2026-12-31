<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { api, type Status } from '../api'

const status = ref<Status | null>(null)
const info = ref<Record<string, unknown> | null>(null)
const message = ref('')

const apiKey = ref('')
const baseUrl = ref('')
const model = ref('')
const reasoningModel = ref('')
const llmMsg = ref('')
const llmSaving = ref(false)

async function refresh() {
  status.value = await api.status()
}

async function resetSeen() {
  await api.resetSeen()
  message.value = '已重置「已看」记录，推送将从头开始'
}

async function saveLlm() {
  llmSaving.value = true
  llmMsg.value = ''
  try {
    const r = await api.saveLlmSettings({
      api_key: apiKey.value || undefined,
      base_url: baseUrl.value || undefined,
      model: model.value || undefined,
      reasoning_model: reasoningModel.value || undefined,
    })
    apiKey.value = ''
    llmMsg.value = r.ai_ready ? '已保存并生效' : '已保存（尚未配置 API Key）'
    info.value = await api.settings()
    await refresh()
  } catch (e) {
    llmMsg.value = `保存失败：${(e as Error).message}`
  } finally {
    llmSaving.value = false
  }
}

onMounted(async () => {
  await refresh()
  info.value = await api.settings()
  baseUrl.value = String(info.value.llm_base_url || '')
  model.value = String(info.value.llm_model || '')
  reasoningModel.value = String(info.value.llm_model_reasoning || '')
})
</script>

<template>
  <div class="page">
    <h1 class="page-title">状态与设置</h1>
    <p class="mono hint">
      论文在线获取，本地只保存你关心过的论文（喜欢 / 收藏 / 文件夹 / 笔记 / AI 结果）。
      配置在项目根目录 <code>.env</code> 中修改（修改后重启服务生效）。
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
        <span>{{ status.ai_ready ? `已配置（${status.llm_model}）` : '未配置 LLM_API_KEY' }}</span>
      </div>
      <div class="panel-actions">
        <button class="btn" @click="refresh">刷新状态</button>
        <button class="btn" @click="resetSeen">重置已看</button>
      </div>
      <p v-if="message" class="mono">{{ message }}</p>
    </section>

    <section class="panel">
      <h2 class="section-title">AI 配置（OpenAI 兼容接口，默认 DeepSeek）</h2>
      <p class="mono hint-sm">
        填写后立即生效并保存到本地 .env；也可以手改 .env 后重启。
      </p>
      <label class="field">
        <span class="label">API Key</span>
        <input
          v-model="apiKey"
          type="password"
          :placeholder="info?.llm_key_set ? '已配置（留空则不修改）' : 'sk-...'"
        />
      </label>
      <label class="field">
        <span class="label">Base URL</span>
        <input v-model="baseUrl" placeholder="https://api.deepseek.com" />
      </label>
      <label class="field">
        <span class="label">模型</span>
        <input v-model="model" placeholder="deepseek-chat" />
      </label>
      <label class="field">
        <span class="label">分析模型</span>
        <input v-model="reasoningModel" placeholder="deepseek-reasoner" />
      </label>
      <div class="panel-actions">
        <button class="btn primary" :disabled="llmSaving" @click="saveLlm">
          {{ llmSaving ? '保存中…' : '保存 AI 配置' }}
        </button>
        <span v-if="llmMsg" class="mono">{{ llmMsg }}</span>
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
  align-items: center;
  gap: 10px;
  margin-top: 10px;
}
.section-title {
  font-family: var(--serif);
  font-weight: 500;
  font-size: 18px;
  margin: 0;
}
.hint-sm {
  margin: 0 0 6px;
}
.field {
  display: flex;
  align-items: center;
  gap: 12px;
  font-size: 14px;
}
.field input {
  flex: 1;
  max-width: 420px;
  font-family: var(--mono);
  font-size: 13px;
  padding: 6px 10px;
  border-radius: 8px;
  border: 1px solid var(--line-strong);
  background: var(--bg);
  outline: none;
}
.field input:focus {
  border-color: var(--accent);
}
code {
  font-family: var(--mono);
  background: var(--bg-soft);
  padding: 1px 5px;
  border-radius: 4px;
}
</style>
