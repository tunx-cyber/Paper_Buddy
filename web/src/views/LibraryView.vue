<script setup lang="ts">
import { onMounted, ref } from 'vue'
import PaperCard from '../components/PaperCard.vue'
import { api, type Card, type Folder } from '../api'

const kind = ref('all')
const cards = ref<Card[]>([])
const folders = ref<Folder[]>([])
const aiReady = ref(false)
const newFolder = ref('')
const loading = ref(false)
const error = ref('')

const kinds = [
  { key: 'all', label: '全部' },
  { key: 'liked', label: '喜欢' },
  { key: 'saved', label: '收藏' },
  { key: 'note', label: '有笔记' },
  { key: 'hidden', label: '不感兴趣' },
]

async function loadFolders() {
  folders.value = (await api.folders()).folders
}

async function load() {
  loading.value = true
  error.value = ''
  try {
    cards.value = (await api.library(kind.value)).cards
  } catch (e) {
    error.value = (e as Error).message
  } finally {
    loading.value = false
  }
}

async function select(k: string) {
  kind.value = k
  await load()
}

async function createFolder() {
  const name = newFolder.value.trim()
  if (!name) return
  error.value = ''
  try {
    await api.createFolder(name)
    newFolder.value = ''
    await loadFolders()
  } catch (e) {
    error.value = (e as Error).message
  }
}

async function removeFolder(f: Folder) {
  if (!confirm(`删除文件夹「${f.name}」？（不会删除论文本身）`)) return
  await api.deleteFolder(f.id)
  await loadFolders()
  if (kind.value === `folder:${f.id}`) await select('all')
}

function updateCard(card: Card) {
  const i = cards.value.findIndex((x) => x.id === card.id)
  if (i >= 0) cards.value[i] = card
}

onMounted(async () => {
  const st = await api.status()
  aiReady.value = st.ai_ready
  await loadFolders()
  await load()
})
</script>

<template>
  <div class="library">
    <aside class="side">
      <h1 class="side-title">我的库</h1>
      <button
        v-for="k in kinds"
        :key="k.key"
        class="side-item"
        :class="{ active: kind === k.key }"
        @click="select(k.key)"
      >
        {{ k.label }}
      </button>

      <div class="side-section mono">文件夹</div>
      <div v-for="f in folders" :key="f.id" class="folder-row">
        <button
          class="side-item grow"
          :class="{ active: kind === `folder:${f.id}` }"
          @click="select(`folder:${f.id}`)"
        >
          {{ f.name }} <span class="mono">{{ f.count }}</span>
        </button>
        <button class="x mono" title="删除文件夹" @click="removeFolder(f)">×</button>
      </div>
      <form class="new-folder" @submit.prevent="createFolder">
        <input v-model="newFolder" placeholder="新建文件夹…" />
        <button class="btn" type="submit">+</button>
      </form>

      <div class="side-section mono">导出当前列表</div>
      <div class="export-row">
        <a class="btn" :href="`/api/export?kind=${encodeURIComponent(kind)}&format=bibtex`">BibTeX</a>
        <a class="btn" :href="`/api/export?kind=${encodeURIComponent(kind)}&format=markdown`">Markdown</a>
        <a class="btn" :href="`/api/export?kind=${encodeURIComponent(kind)}&format=json`">JSON</a>
      </div>
    </aside>

    <main class="content">
      <p v-if="error" class="error">{{ error }}</p>
      <p v-if="loading" class="mono">加载中…</p>
      <p v-else-if="!cards.length" class="mono empty">这里还没有论文</p>
      <PaperCard
        v-for="c in cards"
        :key="c.id"
        :card="c"
        :folders="folders"
        :ai-ready="aiReady"
        @changed="updateCard"
      />
    </main>
  </div>
</template>

<style scoped>
.library {
  display: flex;
  height: calc(100vh - 56px);
}
.side {
  width: 240px;
  flex-shrink: 0;
  border-right: 1px solid var(--line);
  padding: 20px 14px;
  overflow-y: auto;
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.side-title {
  font-family: var(--serif);
  font-weight: 500;
  font-size: 22px;
  margin: 0 0 10px 8px;
}
.side-item {
  text-align: left;
  border: none;
  background: none;
  padding: 7px 10px;
  border-radius: 8px;
  font-size: 14px;
  color: var(--ink-2);
}
.side-item:hover {
  background: var(--bg-soft);
}
.side-item.active {
  background: var(--accent-soft);
  color: var(--accent-hover);
  font-weight: 500;
}
.side-section {
  margin: 16px 0 4px 8px;
  letter-spacing: 0.06em;
  text-transform: uppercase;
  font-size: 11px;
}
.folder-row {
  display: flex;
  align-items: center;
}
.grow {
  flex: 1;
}
.x {
  border: none;
  background: none;
  color: var(--ink-3);
  padding: 4px 8px;
}
.x:hover {
  color: var(--err);
}
.new-folder {
  display: flex;
  gap: 6px;
  margin-top: 6px;
  padding: 0 4px;
}
.new-folder input {
  flex: 1;
  min-width: 0;
  border: 1px solid var(--line-strong);
  border-radius: 8px;
  padding: 5px 8px;
  background: var(--bg-card);
  font-family: var(--sans);
  font-size: 13px;
}
.export-row {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  padding: 0 4px;
}
.content {
  flex: 1;
  overflow-y: auto;
  padding: 20px 28px 60px;
  max-width: 940px;
}
.empty {
  margin-top: 30px;
}
.error {
  color: var(--err);
}
</style>
