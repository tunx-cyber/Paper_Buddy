<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { api, type Status } from '../api'

const status = ref<Status | null>(null)
const info = ref<Record<string, unknown> | null>(null)

// ---- AI 配置 ----
const apiKey = ref('')
const baseUrl = ref('')
const model = ref('')
const reasoningModel = ref('')
const llmMsg = ref('')
const llmSaving = ref(false)

// ---- 论文源 ----
const categories = ref('')
const venues = ref('')
const windowDays = ref(30)
const cacheMinutes = ref(30)
const srcMsg = ref('')
const srcSaving = ref(false)

// ---- 数据目录 ----
const dataDir = ref('')
const newDataDir = ref('')
const migrate = ref(true)
const dirMsg = ref('')
const dirSaving = ref(false)

// ---- 维护 ----
const maintMsg = ref('')

async function refresh() {
  status.value = await api.status()
  info.value = await api.settings()
}

function fillFromSettings() {
  const v = info.value || {}
  baseUrl.value = String(v.llm_base_url || '')
  model.value = String(v.llm_model || '')
  reasoningModel.value = String(v.llm_model_reasoning || '')
  categories.value = (v.arxiv_categories as string[] | undefined)?.join(', ') || ''
  venues.value = (v.venues as string[] | undefined)?.join(', ') || ''
  windowDays.value = Number(v.feed_window_days || 30)
  cacheMinutes.value = Number(v.source_cache_minutes || 30)
  dataDir.value = String(v.data_dir || '')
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
    await refresh()
  } catch (e) {
    llmMsg.value = `保存失败：${(e as Error).message}`
  } finally {
    llmSaving.value = false
  }
}

async function saveSources() {
  srcSaving.value = true
  srcMsg.value = ''
  try {
    await api.saveSourceSettings({
      arxiv_categories: categories.value,
      venues: venues.value,
      feed_window_days: Number(windowDays.value),
      source_cache_minutes: Number(cacheMinutes.value),
    })
    srcMsg.value = '已保存并生效（在线源缓存已清空）'
    await refresh()
  } catch (e) {
    srcMsg.value = `保存失败：${(e as Error).message}`
  } finally {
    srcSaving.value = false
  }
}

async function saveDataDir() {
  if (!newDataDir.value.trim()) {
    dirMsg.value = '请输入新的数据目录路径'
    return
  }
  dirSaving.value = true
  dirMsg.value = ''
  try {
    const r = await api.saveDataDir(newDataDir.value.trim(), migrate.value)
    if (!r.changed) {
      dirMsg.value = '数据目录未变化'
    } else {
      dirMsg.value = `已保存到 ${r.data_dir}${r.requires_restart ? '，重启应用后生效' : ''}`
      fillFromSettings()
    }
    await refresh()
  } catch (e) {
    dirMsg.value = `保存失败：${(e as Error).message}`
  } finally {
    dirSaving.value = false
  }
}

async function clearCache(what: 'figures' | 'pdfs') {
  maintMsg.value = ''
  try {
    const r = await api.clearCache(what)
    maintMsg.value =
      what === 'figures' ? `已清理 ${r.figures} 个配图缓存` : `已清理 ${r.pdfs} 个 PDF 缓存`
    await refresh()
  } catch (e) {
    maintMsg.value = `清理失败：${(e as Error).message}`
  }
}

async function resetSeen() {
  await api.resetSeen()
  maintMsg.value = '已重置「已看」记录，推送将从头开始'
  await refresh()
}

async function quitApp() {
  if (!confirm('退出 Paper Buddy？重新打开后生效数据目录等设置。')) return
  try {
    await api.quitApp()
  } catch (e) {
    maintMsg.value = `退出失败：${(e as Error).message}`
  }
}

onMounted(async () => {
  await refresh()
  fillFromSettings()
})
</script>

<template>
  <div class="page">
    <h1 class="page-title">设置</h1>
    <p class="mono hint">
      所有设置保存在本地数据库（随数据目录一起迁移），重启后仍生效；仅「数据目录」保存在 .env 中作为引导配置。
    </p>

    <!-- AI 配置 -->
    <section class="panel">
      <h2 class="section-title">AI 配置</h2>
      <p class="mono hint-sm">OpenAI 兼容接口，默认 DeepSeek。保存后立即生效。</p>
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
        <span class="label">默认模型</span>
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

    <!-- 论文源 -->
    <section class="panel">
      <h2 class="section-title">论文源</h2>
      <p class="mono hint-sm">论文在线获取；这里配置推送与搜索关注的分类和顶会顶刊。</p>
      <label class="field">
        <span class="label">arXiv 分类</span>
        <input v-model="categories" placeholder="cs.AI, cs.LG, cs.CL, cs.CV, cs.IR, cs.RO" />
      </label>
      <label class="field">
        <span class="label">顶会顶刊</span>
        <input v-model="venues" placeholder="iclr, neurips, icml, cvpr, acl, emnlp" />
      </label>
      <label class="field">
        <span class="label">arXiv 推送窗口</span>
        <input v-model.number="windowDays" type="number" min="1" max="365" />
        <span class="mono unit">天</span>
      </label>
      <label class="field">
        <span class="label">在线源缓存</span>
        <input v-model.number="cacheMinutes" type="number" min="1" max="1440" />
        <span class="mono unit">分钟</span>
      </label>
      <p class="mono hint-sm">
        可用场馆：iclr / neurips / icml / cvpr / iccv / eccv / acl / emnlp / naacl / eacl / coling / tpami / tacl / jmlr
      </p>
      <div class="panel-actions">
        <button class="btn primary" :disabled="srcSaving" @click="saveSources">
          {{ srcSaving ? '保存中…' : '保存论文源' }}
        </button>
        <span v-if="srcMsg" class="mono">{{ srcMsg }}</span>
      </div>
    </section>

    <!-- 数据目录 -->
    <section class="panel">
      <h2 class="section-title">数据目录</h2>
      <p class="mono hint-sm">
        保存本地库（SQLite，含所有设置）、配图与 PDF 缓存的位置。修改后需重启应用生效。
      </p>
      <div class="row">
        <span class="label">当前目录</span>
        <span class="mono">{{ dataDir || '—' }}</span>
      </div>
      <label class="field">
        <span class="label">新目录路径</span>
        <input v-model="newDataDir" placeholder="/path/to/paperbuddy-data 或 ./data2" />
      </label>
      <label class="check">
        <input v-model="migrate" type="checkbox" />
        把现有数据（数据库、配图、PDF）复制到新目录
      </label>
      <div class="panel-actions">
        <button class="btn primary" :disabled="dirSaving" @click="saveDataDir">
          {{ dirSaving ? '保存中…' : '保存数据目录' }}
        </button>
        <button v-if="status?.desktop" class="btn" @click="quitApp">退出应用</button>
        <span v-if="dirMsg" class="mono">{{ dirMsg }}</span>
      </div>
      <p v-if="status && !status.desktop" class="mono hint-sm">
        浏览器模式：保存后请手动重启后端服务（Ctrl+C 后重新运行）。
      </p>
    </section>

    <!-- 维护 -->
    <section class="panel">
      <h2 class="section-title">维护</h2>
      <div class="panel-actions">
        <button class="btn" @click="resetSeen">重置已看</button>
        <button class="btn" @click="clearCache('figures')">清理配图缓存</button>
        <button class="btn" @click="clearCache('pdfs')">清理 PDF 缓存</button>
      </div>
      <p v-if="maintMsg" class="mono">{{ maintMsg }}</p>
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
  margin-bottom: 18px;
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
  gap: 9px;
}
.section-title {
  font-family: var(--serif);
  font-weight: 500;
  font-size: 18px;
  margin: 0;
}
.hint-sm {
  margin: 0 0 4px;
  line-height: 1.6;
}
.row {
  display: flex;
  gap: 12px;
  font-size: 14px;
  align-items: center;
}
.field {
  display: flex;
  align-items: center;
  gap: 12px;
  font-size: 14px;
}
.label {
  width: 130px;
  flex-shrink: 0;
  color: var(--ink-3);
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
.unit {
  color: var(--ink-3);
}
.check {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 13px;
  color: var(--ink-3);
  margin-left: 142px;
  cursor: pointer;
}
.check input {
  accent-color: var(--accent);
}
.panel-actions {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-top: 6px;
  flex-wrap: wrap;
}
</style>
