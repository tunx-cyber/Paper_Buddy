<script setup lang="ts">
import { computed, onUnmounted, ref, watch } from 'vue'
import { api, type Card, type Folder } from '../api'
import { renderMarkdown } from '../markdown'

const props = defineProps<{
  card: Card
  fullscreen?: boolean
  folders?: Folder[]
  aiReady?: boolean
}>()
const emit = defineEmits<{ (e: 'changed', card: Card): void }>()

const c = ref<Card>({ ...props.card })
watch(
  () => props.card,
  (v) => (c.value = { ...v }),
)

const showZh = ref(Boolean(c.value.abstract_zh))
const aiTab = ref<'glance' | 'credibility' | null>(null)
const aiResult = ref<{ glance?: string; credibility?: string }>({})
const aiLoading = ref<'glance' | 'credibility' | null>(null)
const aiStatus = ref('')
let aiAbort: AbortController | null = null
const translateLoading = ref(false)
const error = ref('')
const showNote = ref(false)
const noteDraft = ref(c.value.note || '')
const showFolders = ref(false)
const figFailed = ref(false)

const date = computed(() => new Date(c.value.published_at).toLocaleDateString('zh-CN'))
const authors = computed(() => {
  const a = c.value.authors || []
  return a.length > 4 ? a.slice(0, 4).join(', ') + ' 等' : a.join(', ')
})
const aiHtml = computed(() =>
  aiTab.value && aiResult.value[aiTab.value] ? renderMarkdown(aiResult.value[aiTab.value]!) : '',
)

async function toggle(kind: 'like' | 'save' | 'hide') {
  const map: Record<
    'like' | 'save' | 'hide',
    { field: 'liked' | 'saved' | 'hidden'; on: string; off: string }
  > = {
    like: { field: 'liked', on: 'like', off: 'unlike' },
    save: { field: 'saved', on: 'save', off: 'unsave' },
    hide: { field: 'hidden', on: 'hide', off: 'unhide' },
  }
  const m = map[kind]
  const cur = c.value[m.field]
  c.value[m.field] = !cur
  emit('changed', { ...c.value })
  try {
    await api.event(c.value.id, cur ? m.off : m.on)
  } catch (e) {
    c.value[m.field] = cur
    error.value = (e as Error).message
  }
}

async function translate() {
  if (c.value.abstract_zh) {
    showZh.value = !showZh.value
    return
  }
  translateLoading.value = true
  error.value = ''
  try {
    const r = await api.translate(c.value.id)
    c.value.abstract_zh = r.text
    showZh.value = true
    emit('changed', { ...c.value })
  } catch (e) {
    error.value = (e as Error).message
  } finally {
    translateLoading.value = false
  }
}

async function analyze(kind: 'glance' | 'credibility') {
  if (aiTab.value === kind) {
    aiAbort?.abort()
    aiAbort = null
    aiLoading.value = null
    aiStatus.value = ''
    aiTab.value = null
    return
  }
  aiAbort?.abort()
  aiAbort = null
  aiTab.value = kind
  aiStatus.value = ''
  aiLoading.value = null
  if (aiResult.value[kind]) return

  error.value = ''
  aiLoading.value = kind
  const ctrl = new AbortController()
  aiAbort = ctrl
  let acc = ''
  let lastRender = 0
  let timer: number | null = null

  const flush = () => {
    aiResult.value[kind] = acc
    lastRender = performance.now()
  }
  const schedule = () => {
    if (timer !== null) return
    const wait = Math.max(0, 70 - (performance.now() - lastRender))
    timer = window.setTimeout(() => {
      timer = null
      flush()
    }, wait)
  }

  await api.analyzeStream(
    c.value.id,
    kind,
    {
      onStatus: (t) => (aiStatus.value = t),
      onDelta: (t) => {
        if (aiAbort !== ctrl) return
        acc += t
        if (aiLoading.value) aiLoading.value = null
        schedule()
      },
      onDone: async (cached) => {
        if (timer !== null) {
          clearTimeout(timer)
          timer = null
        }
        flush()
        aiStatus.value = ''
        aiLoading.value = null
        aiAbort = null
        if (kind === 'glance') c.value.has_glance = true
        else c.value.has_credibility = true
        emit('changed', { ...c.value })
        if (!cached) {
          try {
            await api.event(c.value.id, 'ai')
          } catch {
            /* ignore */
          }
        }
      },
      onError: (t) => {
        if (aiAbort !== ctrl) return
        if (timer !== null) {
          clearTimeout(timer)
          timer = null
        }
        error.value = t
        aiLoading.value = null
        aiStatus.value = ''
        aiAbort = null
        if (!acc) aiTab.value = null
        else flush()
      },
    },
    ctrl.signal,
  )
  if (aiLoading.value === kind) aiLoading.value = null
}

onUnmounted(() => aiAbort?.abort())

async function saveNote() {
  error.value = ''
  try {
    await api.note(c.value.id, noteDraft.value)
    c.value.note = noteDraft.value.trim() || null
    emit('changed', { ...c.value })
    showNote.value = false
  } catch (e) {
    error.value = (e as Error).message
  }
}

async function toggleFolder(f: Folder) {
  const has = c.value.folders.some((x) => x.id === f.id)
  error.value = ''
  try {
    if (has) await api.removeFromFolder(f.id, c.value.id)
    else await api.addToFolder(f.id, c.value.id)
    c.value.folders = has
      ? c.value.folders.filter((x) => x.id !== f.id)
      : [...c.value.folders, { id: f.id, name: f.name }]
    emit('changed', { ...c.value })
  } catch (e) {
    error.value = (e as Error).message
  }
}

async function copyLink() {
  try {
    await navigator.clipboard.writeText(c.value.url)
  } catch {
    /* ignore */
  }
}
</script>

<template>
  <article class="card" :class="{ fullscreen }">
    <div class="card-head">
      <div class="chips">
        <span v-if="c.reason" class="chip accent">&gt; {{ c.reason }}</span>
        <span v-if="c.primary_category" class="chip">{{ c.primary_category }}</span>
        <span class="chip">{{ date }}</span>
        <span v-if="c.liked" class="chip accent">♥ 喜欢</span>
        <span v-if="c.saved" class="chip accent">★ 收藏</span>
      </div>
      <button class="copy mono" title="复制链接" @click="copyLink">复制链接</button>
    </div>

    <div v-if="c.figure && !figFailed" class="figure">
      <img :src="c.figure" :alt="c.title" loading="lazy" @error="figFailed = true" />
    </div>
    <div v-else class="figure placeholder">
      <span class="mono">no figure</span>
    </div>

    <h1 class="title">{{ c.title }}</h1>
    <p class="meta mono">{{ authors }} · arXiv:{{ c.id }}</p>

    <div class="abstract">
      <p v-if="showZh && c.abstract_zh">{{ c.abstract_zh }}</p>
      <p v-else>{{ c.abstract_clean }}</p>
      <button v-if="c.abstract_zh" class="link-btn mono" @click="showZh = !showZh">
        {{ showZh ? '显示原文' : '显示中文' }}
      </button>
    </div>

    <p v-if="c.note" class="note">
      <span class="mono">笔记</span>
      {{ c.note }}
    </p>

    <div class="actions">
      <button class="btn" :class="{ active: c.liked }" @click="toggle('like')">
        {{ c.liked ? '♥ 已喜欢' : '♡ 喜欢' }}
      </button>
      <button class="btn" :class="{ active: c.saved }" @click="toggle('save')">
        {{ c.saved ? '★ 已收藏' : '☆ 收藏' }}
      </button>
      <button class="btn" :class="{ active: c.hidden }" @click="toggle('hide')">不感兴趣</button>
      <button class="btn" :disabled="translateLoading" @click="translate">
        {{ translateLoading ? '翻译中…' : showZh ? '原文' : '翻译摘要' }}
      </button>
      <span class="spacer" />
      <div class="folder-wrap">
        <button class="btn" @click="showFolders = !showFolders">
          文件夹{{ c.folders.length ? ` (${c.folders.length})` : '' }}
        </button>
        <div v-if="showFolders" class="folder-menu">
          <p v-if="!folders || !folders.length" class="mono">还没有文件夹，去「库」创建</p>
          <label v-for="f in folders || []" :key="f.id" class="folder-item">
            <input
              type="checkbox"
              :checked="c.folders.some((x) => x.id === f.id)"
              @change="toggleFolder(f)"
            />
            {{ f.name }}
          </label>
        </div>
      </div>
      <button class="btn" @click="showNote = !showNote">笔记</button>
      <a class="btn" :href="c.url" target="_blank" rel="noreferrer">arXiv</a>
      <a class="btn" :href="c.pdf_url" target="_blank" rel="noreferrer">PDF</a>
    </div>

    <div v-if="showNote" class="note-box">
      <textarea v-model="noteDraft" rows="3" placeholder="写下你的笔记…" />
      <div class="row">
        <button class="btn primary" @click="saveNote">保存</button>
        <button class="btn" @click="showNote = false">取消</button>
      </div>
    </div>

    <div v-if="aiReady" class="ai-row">
      <button class="btn" :class="{ active: aiTab === 'glance' }" @click="analyze('glance')">
        &gt; AI 解读
      </button>
      <button
        class="btn"
        :class="{ active: aiTab === 'credibility' }"
        @click="analyze('credibility')"
      >
        &gt; 实验可靠性
      </button>
    </div>

    <div v-if="aiTab" class="ai-panel">
      <div v-if="aiLoading || (!aiResult[aiTab] && aiStatus)" class="mono ai-loading">
        &gt; {{ aiStatus || (aiTab === 'glance' ? '正在解读…' : '正在分析实验数据…') }}
      </div>
      <div v-if="aiHtml" class="markdown" :class="{ streaming: aiLoading === null && aiAbort }" v-html="aiHtml" />
      <div v-if="aiStatus && aiResult[aiTab]" class="mono ai-status">&gt; {{ aiStatus }}</div>
      <p v-if="aiTab === 'credibility'" class="disclaimer mono">
        以上为 AI 基于论文全文的推断，仅供参考，不构成事实指控。
      </p>
    </div>

    <p v-if="error" class="error">{{ error }}</p>
  </article>
</template>

<style scoped>
.card {
  background: var(--bg-card);
  border: 1px solid var(--line);
  border-radius: var(--radius);
  padding: 22px 24px;
  box-shadow: var(--shadow);
  margin-bottom: 20px;
}
.card.fullscreen {
  margin: 0;
  border-radius: 0;
  border: none;
  border-bottom: 1px solid var(--line);
  box-shadow: none;
  min-height: 100%;
  display: flex;
  flex-direction: column;
  padding: 28px max(24px, calc((100vw - 900px) / 2));
}
.card-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 12px;
  gap: 12px;
}
.chips {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}
.copy {
  background: none;
  border: none;
  color: var(--ink-3);
  padding: 4px;
}
.copy:hover {
  color: var(--accent);
}
.figure {
  border-radius: 10px;
  overflow: hidden;
  border: 1px solid var(--line);
  background: var(--bg-soft);
  margin-bottom: 16px;
  max-height: 320px;
  display: flex;
  align-items: center;
  justify-content: center;
}
.figure img {
  max-width: 100%;
  max-height: 320px;
  object-fit: contain;
  display: block;
}
.figure.placeholder {
  height: 90px;
}
.card.fullscreen .figure {
  max-height: 36vh;
}
.card.fullscreen .figure img {
  max-height: 36vh;
}
.title {
  font-family: var(--serif);
  font-weight: 500;
  font-size: 26px;
  line-height: 1.28;
  margin: 0 0 8px;
  letter-spacing: -0.01em;
}
.card.fullscreen .title {
  font-size: 30px;
}
.meta {
  margin: 0 0 14px;
}
.abstract p {
  margin: 0 0 6px;
  color: var(--ink-2);
  font-size: 15px;
  line-height: 1.7;
}
.link-btn {
  background: none;
  border: none;
  color: var(--accent);
  padding: 0;
}
.note {
  background: var(--accent-soft);
  border-radius: 8px;
  padding: 8px 12px;
  font-size: 14px;
}
.note .mono {
  margin-right: 8px;
  color: var(--accent-hover);
}
.actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: center;
  margin-top: 16px;
}
.actions .spacer {
  flex: 1;
}
.folder-wrap {
  position: relative;
}
.folder-menu {
  position: absolute;
  right: 0;
  top: calc(100% + 6px);
  background: var(--bg-card);
  border: 1px solid var(--line-strong);
  border-radius: 10px;
  padding: 10px 14px;
  min-width: 180px;
  z-index: 10;
  box-shadow: var(--shadow);
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.folder-item {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 14px;
  cursor: pointer;
}
.note-box {
  margin-top: 12px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.note-box textarea {
  font-family: var(--sans);
  font-size: 14px;
  border: 1px solid var(--line-strong);
  border-radius: 10px;
  padding: 10px;
  background: var(--bg);
  resize: vertical;
}
.row {
  display: flex;
  gap: 8px;
}
.ai-row {
  display: flex;
  gap: 8px;
  margin-top: 14px;
}
.ai-panel {
  margin-top: 12px;
  background: var(--bg-soft);
  border: 1px solid var(--line);
  border-radius: 10px;
  padding: 14px 18px;
}
.ai-loading {
  padding: 6px 0;
}
.disclaimer {
  margin-top: 10px;
  color: var(--ink-3);
}
.error {
  color: var(--err);
  font-size: 13px;
  margin-top: 8px;
}
</style>
