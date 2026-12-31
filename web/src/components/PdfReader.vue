<script setup lang="ts">
import { nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import * as pdfjsLib from 'pdfjs-dist'
import workerSrc from 'pdfjs-dist/build/pdf.worker.min.mjs?url'
import { closeReader, readerPaper } from '../stores/reader'

pdfjsLib.GlobalWorkerOptions.workerSrc = workerSrc

const DEFAULT_SCALE = 1.15
const MIN_SCALE = 0.5
const MAX_SCALE = 3

let pdfDoc: any = null
let observer: IntersectionObserver | null = null
const pageEls: HTMLElement[] = []
const renderedScale = new Map<number, number>()
const rendering = new Set<number>()
let renderToken = 0

const scroller = ref<HTMLElement | null>(null)
const pagesHost = ref<HTMLElement | null>(null)
const numPages = ref(0)
const currentPage = ref(1)
const scale = ref(DEFAULT_SCALE)
const loading = ref(false)
const error = ref('')
let baseW = 612
let baseH = 792

function pdfUrl(): string {
  const p = readerPaper.value
  return p ? `/api/pdf/${p.id}` : ''
}

async function loadDoc() {
  const paper = readerPaper.value
  if (!paper) return
  loading.value = true
  error.value = ''
  numPages.value = 0
  currentPage.value = 1
  scale.value = DEFAULT_SCALE
  renderedScale.clear()
  rendering.clear()
  destroyDoc()
  await nextTick()
  if (!pagesHost.value) await nextTick()
  try {
    pdfDoc = await pdfjsLib.getDocument({ url: pdfUrl() }).promise
    numPages.value = pdfDoc.numPages
    const p1 = await pdfDoc.getPage(1)
    const vp = p1.getViewport({ scale: 1 })
    baseW = vp.width
    baseH = vp.height
    buildPlaceholders()
    observePages()
  } catch (e) {
    const msg = (e as Error)?.message || String(e)
    error.value = `PDF 加载失败：${msg}（可尝试「新标签打开」）`
  } finally {
    loading.value = false
  }
}

function destroyDoc() {
  observer?.disconnect()
  observer = null
  pageEls.length = 0
  if (pdfDoc) {
    pdfDoc.destroy().catch(() => {})
    pdfDoc = null
  }
  if (pagesHost.value) pagesHost.value.innerHTML = ''
}

function pageSize(page?: number) {
  const w = baseW * scale.value
  const h = baseH * scale.value
  return { w: Math.round(w), h: Math.round(h) }
}

function buildPlaceholders() {
  const host = pagesHost.value
  if (!host) return
  host.innerHTML = ''
  pageEls.length = 0
  const { w, h } = pageSize()
  for (let i = 1; i <= numPages.value; i++) {
    const el = document.createElement('div')
    el.className = 'pdf-page'
    el.dataset.page = String(i)
    el.style.width = `${w}px`
    el.style.height = `${h}px`
    host.appendChild(el)
    pageEls.push(el)
  }
}

function observePages() {
  const root = scroller.value
  if (!root) return
  observer = new IntersectionObserver(
    (entries) => {
      for (const en of entries) {
        const el = en.target as HTMLElement
        const pageNum = Number(el.dataset.page)
        if (en.isIntersecting) {
          renderPage(pageNum)
          if (en.intersectionRatio > 0.35) currentPage.value = pageNum
        }
      }
    },
    { root, rootMargin: '600px 0px' },
  )
  pageEls.forEach((el) => observer!.observe(el))
}

async function renderPage(pageNum: number) {
  if (!pdfDoc) return
  if (renderedScale.get(pageNum) === scale.value) return
  if (rendering.has(pageNum)) return
  const el = pageEls[pageNum - 1]
  if (!el) return
  rendering.add(pageNum)
  const token = renderToken
  try {
    const page = await pdfDoc.getPage(pageNum)
    if (token !== renderToken) return
    const viewport = page.getViewport({ scale: scale.value })
    const dpr = Math.min(window.devicePixelRatio || 1, 2)
    let canvas = el.querySelector('canvas') as HTMLCanvasElement | null
    if (!canvas) {
      canvas = document.createElement('canvas')
      el.appendChild(canvas)
    }
    canvas.width = Math.floor(viewport.width * dpr)
    canvas.height = Math.floor(viewport.height * dpr)
    canvas.style.width = `${Math.floor(viewport.width)}px`
    canvas.style.height = `${Math.floor(viewport.height)}px`
    el.style.width = `${Math.floor(viewport.width)}px`
    el.style.height = `${Math.floor(viewport.height)}px`
    const ctx = canvas.getContext('2d')!
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
    ctx.clearRect(0, 0, viewport.width, viewport.height)
    if (!pdfDoc) return
    await page.render({ canvasContext: ctx, canvas, viewport }).promise
    if (token !== renderToken) return
    renderedScale.set(pageNum, scale.value)
  } catch {
    /* 渲染被取消或失败，保留占位 */
  } finally {
    rendering.delete(pageNum)
  }
}

function setScale(next: number) {
  const s = Math.min(MAX_SCALE, Math.max(MIN_SCALE, Number(next.toFixed(2))))
  if (s === scale.value) return
  scale.value = s
  renderToken += 1
  renderedScale.clear()
  rendering.clear()
  for (const el of pageEls) {
    el.innerHTML = ''
  }
  const { w, h } = pageSize()
  for (const el of pageEls) {
    el.style.width = `${w}px`
    el.style.height = `${h}px`
  }
  // 重新渲染当前页附近
  const around = [currentPage.value - 1, currentPage.value, currentPage.value + 1]
  around.filter((n) => n >= 1 && n <= numPages.value).forEach((n) => renderPage(n))
  // 保持当前页位置
  nextTick(() => scrollToPage(currentPage.value, false))
}

function scrollToPage(n: number, smooth = true) {
  const el = pageEls[n - 1]
  if (!el || !scroller.value) return
  scroller.value.scrollTo({ top: el.offsetTop - 12, behavior: smooth ? 'smooth' : 'auto' })
  currentPage.value = n
}

function goPage(delta: number) {
  const n = Math.min(numPages.value, Math.max(1, currentPage.value + delta))
  scrollToPage(n)
}

function openExternal() {
  const p = readerPaper.value
  if (p) window.open(p.pdf_url || pdfUrl(), '_blank')
}

function onKey(e: KeyboardEvent) {
  if (!readerPaper.value) return
  if (e.key === 'Escape') {
    e.preventDefault()
    closeReader()
  } else if (e.key === '+' || e.key === '=') {
    e.preventDefault()
    setScale(scale.value + 0.15)
  } else if (e.key === '-') {
    e.preventDefault()
    setScale(scale.value - 0.15)
  } else if (e.key === '0') {
    e.preventDefault()
    setScale(DEFAULT_SCALE)
  }
}

function start() {
  if (!readerPaper.value) return
  document.body.style.overflow = 'hidden'
  loadDoc()
}

// 组件在打开时才创建（v-if），因此挂载时直接加载；
// 阅读器已打开时切换到另一篇论文则重新加载
watch(
  () => readerPaper.value?.id,
  (id, prev) => {
    if (id && prev && id !== prev) start()
  },
)

onMounted(() => {
  window.addEventListener('keydown', onKey)
  start()
})

onUnmounted(() => {
  window.removeEventListener('keydown', onKey)
  document.body.style.overflow = ''
  destroyDoc()
})
</script>

<template>
  <div v-if="readerPaper" class="pdf-overlay">
    <header class="pdf-bar">
      <button class="btn" title="关闭（Esc）" @click="closeReader">← 返回</button>
      <h2 class="pdf-title">{{ readerPaper.title }}</h2>
      <div class="pdf-controls">
        <button class="btn" :disabled="currentPage <= 1" @click="goPage(-1)">上一页</button>
        <span class="mono page-indicator">{{ currentPage }} / {{ numPages || '…' }}</span>
        <button class="btn" :disabled="currentPage >= numPages" @click="goPage(1)">下一页</button>
        <span class="divider" />
        <button class="btn" title="缩小（-）" @click="setScale(scale - 0.15)">−</button>
        <span class="mono zoom">{{ Math.round(scale * 100) }}%</span>
        <button class="btn" title="放大（+）" @click="setScale(scale + 0.15)">+</button>
        <button class="btn" title="重置缩放（0）" @click="setScale(DEFAULT_SCALE)">重置</button>
        <button class="btn" @click="openExternal">新标签打开</button>
      </div>
    </header>

    <div ref="scroller" class="pdf-scroll" tabindex="0">
      <p v-if="loading" class="mono state">&gt; 正在加载 PDF…（首次打开需先下载）</p>
      <p v-else-if="error" class="mono state error">{{ error }}</p>
      <div ref="pagesHost" class="pdf-pages" />
    </div>
  </div>
</template>

<style scoped>
.pdf-overlay {
  position: fixed;
  inset: 0;
  z-index: 200;
  background: var(--bg-soft);
  display: flex;
  flex-direction: column;
}
.pdf-bar {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 10px 18px;
  background: var(--bg);
  border-bottom: 1px solid var(--line);
  flex-shrink: 0;
}
.pdf-title {
  font-family: var(--serif);
  font-weight: 500;
  font-size: 16px;
  margin: 0;
  flex: 1;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.pdf-controls {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-shrink: 0;
}
.page-indicator,
.zoom {
  min-width: 52px;
  text-align: center;
  color: var(--ink-2);
}
.divider {
  width: 1px;
  height: 20px;
  background: var(--line-strong);
  margin: 0 4px;
}
.pdf-scroll {
  flex: 1;
  overflow: auto;
  outline: none;
  padding: 18px 0 40px;
}
.pdf-pages {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 16px;
}
.pdf-pages :deep(.pdf-page) {
  background: #fff;
  box-shadow: 0 1px 3px rgba(20, 20, 19, 0.12), 0 6px 18px rgba(20, 20, 19, 0.08);
  border-radius: 2px;
  overflow: hidden;
  flex-shrink: 0;
}
.pdf-pages :deep(.pdf-page canvas) {
  display: block;
}
.state {
  text-align: center;
  padding: 40px 20px;
}
.state.error {
  color: var(--err);
}
</style>
