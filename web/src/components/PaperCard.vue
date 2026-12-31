<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { api, paperPayload, type Card, type Folder } from '../api'
import { renderMarkdown } from '../lib/markdown'
import {
  getAiState,
  getTranslateError,
  getTranslation,
  isTranslating,
  toggleAnalyze,
  translateAbstract,
} from '../stores/paperState'
import { openPdf } from '../stores/reader'
import AiPanel from './AiPanel.vue'
import FolderMenu from './FolderMenu.vue'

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

const showZh = ref(false)
const actionError = ref('')
const showNote = ref(false)
const noteDraft = ref(c.value.note || '')
const showFolders = ref(false)
const figFailed = ref(false)

// AI / 翻译状态来自模块级 store：切换页面不会中断流式生成
const ai = computed(() => getAiState(c.value.id))
const zhText = computed(() => getTranslation(c.value.id) || c.value.abstract_zh || '')
const translatingNow = computed(() => isTranslating(c.value.id))
const error = computed(
  () => actionError.value || getTranslateError(c.value.id) || ai.value?.error || '',
)

const date = computed(() => new Date(c.value.published_at).toLocaleDateString('zh-CN'))
const authors = computed(() => {
  const a = c.value.authors || []
  return a.length > 4 ? a.slice(0, 4).join(', ') + ' 等' : a.join(', ')
})
const aiHtml = computed(() => {
  const tab = ai.value?.tab
  if (!tab) return ''
  const text = ai.value?.results[tab]
  return text ? renderMarkdown(text) : ''
})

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
    await api.event(c.value.id, cur ? m.off : m.on, paperPayload(c.value))
  } catch (e) {
    c.value[m.field] = cur
    actionError.value = (e as Error).message
  }
}

async function translate() {
  if (zhText.value) {
    showZh.value = !showZh.value
    return
  }
  await translateAbstract(c.value)
  if (zhText.value) showZh.value = true
}

async function saveNote() {
  actionError.value = ''
  try {
    await api.note(c.value.id, noteDraft.value, paperPayload(c.value))
    c.value.note = noteDraft.value.trim() || null
    emit('changed', { ...c.value })
    showNote.value = false
  } catch (e) {
    actionError.value = (e as Error).message
  }
}

async function toggleFolder(f: Folder) {
  const has = c.value.folders.some((x) => x.id === f.id)
  actionError.value = ''
  try {
    if (has) await api.removeFromFolder(f.id, c.value.id)
    else await api.addToFolder(f.id, c.value.id, paperPayload(c.value))
    c.value.folders = has
      ? c.value.folders.filter((x) => x.id !== f.id)
      : [...c.value.folders, { id: f.id, name: f.name }]
    emit('changed', { ...c.value })
  } catch (e) {
    actionError.value = (e as Error).message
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
        <span v-if="c.venue || c.primary_category" class="chip">{{ c.venue || c.primary_category }}</span>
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
    <p class="meta mono">{{ authors }} · {{ c.id }}</p>

    <div class="abstract">
      <p v-if="showZh && zhText">{{ zhText }}</p>
      <p v-else>{{ c.abstract_clean }}</p>
      <button v-if="zhText" class="link-btn mono" @click="showZh = !showZh">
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
      <button class="btn" :disabled="translatingNow" @click="translate">
        {{
          translatingNow
            ? '翻译中…'
            : zhText
              ? showZh
                ? '显示原文'
                : '显示中文'
              : '翻译摘要'
        }}
      </button>
      <span class="spacer" />
      <div class="folder-wrap">
        <button class="btn" @click="showFolders = !showFolders">
          文件夹{{ c.folders.length ? ` (${c.folders.length})` : '' }}
        </button>
        <FolderMenu
          v-if="showFolders"
          :folders="folders"
          :selected="c.folders"
          @toggle="toggleFolder"
        />
      </div>
      <button class="btn" @click="showNote = !showNote">笔记</button>
      <a class="btn" :href="c.url" target="_blank" rel="noreferrer">原文</a>
      <button class="btn" @click="openPdf(c)">PDF 阅读</button>
    </div>

    <div v-if="showNote" class="note-box">
      <textarea v-model="noteDraft" rows="3" placeholder="写下你的笔记…" />
      <div class="row">
        <button class="btn primary" @click="saveNote">保存</button>
        <button class="btn" @click="showNote = false">取消</button>
      </div>
    </div>

    <div v-if="aiReady" class="ai-row">
      <button
        class="btn"
        :class="{ active: ai?.tab === 'glance' }"
        @click="toggleAnalyze(c, 'glance')"
      >
        &gt; AI 解读
      </button>
      <button
        class="btn"
        :class="{ active: ai?.tab === 'credibility' }"
        @click="toggleAnalyze(c, 'credibility')"
      >
        &gt; 实验可靠性
      </button>
    </div>

    <AiPanel
      v-if="ai?.tab"
      :tab="ai.tab"
      :loading="ai.loading === ai.tab"
      :status="ai.status"
      :html="aiHtml"
      :streaming="ai.streaming"
    />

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
.error {
  color: var(--err);
  font-size: 13px;
  margin-top: 8px;
}
</style>
