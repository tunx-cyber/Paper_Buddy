<script setup lang="ts">
import { nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import PaperCard from '../components/PaperCard.vue'
import { api } from '../api'
import {
  aiReady,
  cards,
  folders,
  initFeed,
  loadMore,
  loading,
  message,
  refreshFeed,
  scrollTop,
  updateCard,
} from '../stores/feed'

const scroller = ref<HTMLElement | null>(null)
const activeIndex = ref(0)
const observed = new WeakSet<Element>()
let observer: IntersectionObserver | null = null
let ignoreScrollUntil = 0

function onScroll() {
  const el = scroller.value
  if (!el) return
  scrollTop.value = el.scrollTop
  if (Date.now() < ignoreScrollUntil) return
  if (el.scrollTop + el.clientHeight >= el.scrollHeight - el.clientHeight * 1.6) {
    loadMore()
  }
}

function scrollToIndex(i: number) {
  const el = scroller.value
  if (!el) return
  const target = el.querySelectorAll('.slide[data-paper]')[i] as HTMLElement | undefined
  target?.scrollIntoView({ behavior: 'smooth' })
  activeIndex.value = i
}

function clickAction(idx: number) {
  const active = document.querySelector('.slide.active') || document.querySelector('.slide')
  const btns = active?.querySelectorAll('.actions .btn')
  ;(btns?.[idx] as HTMLElement | undefined)?.click()
}

async function onKey(e: KeyboardEvent) {
  if ((e.target as HTMLElement)?.tagName.match(/INPUT|TEXTAREA/)) return
  if (e.key === 'j' || e.key === 'ArrowDown') {
    e.preventDefault()
    scrollToIndex(Math.min(cards.value.length - 1, activeIndex.value + 1))
  } else if (e.key === 'k' || e.key === 'ArrowUp') {
    e.preventDefault()
    scrollToIndex(Math.max(0, activeIndex.value - 1))
  } else if (e.key === 'r') {
    await doRefresh()
  } else if (['l', 's', 'h'].includes(e.key)) {
    clickAction({ l: 0, s: 1, h: 2 }[e.key as 'l' | 's' | 'h'])
  }
}

async function doRefresh() {
  ignoreScrollUntil = Date.now() + 400
  await refreshFeed()
  await nextTick()
  scroller.value?.scrollTo({ top: 0 })
  activeIndex.value = 0
  observeSlides()
}

async function syncNow() {
  message.value = '正在同步 arXiv…'
  try {
    await api.sync()
  } catch (e) {
    message.value = (e as Error).message
  }
}

function observeSlides() {
  if (!observer || !scroller.value) return
  scroller.value.querySelectorAll('.slide[data-paper]').forEach((s) => {
    if (observed.has(s)) return
    observed.add(s)
    observer!.observe(s)
  })
}

watch(cards, () => nextTick(observeSlides))

onMounted(async () => {
  window.addEventListener('keydown', onKey)
  await initFeed()

  observer = new IntersectionObserver(
    (entries) => {
      for (const en of entries) {
        if (en.isIntersecting) {
          const slides = Array.from(scroller.value?.querySelectorAll('.slide[data-paper]') || [])
          activeIndex.value = slides.indexOf(en.target as Element)
          slides.forEach((s) => s.classList.remove('active'))
          en.target.classList.add('active')
        }
      }
    },
    { root: scroller.value, threshold: 0.5 },
  )

  const firstVisit = cards.value.length === 0
  if (firstVisit) {
    await loadMore()
  } else {
    // 从其它页面切回：恢复之前的列表和滚动位置，不重新拉取
    ignoreScrollUntil = Date.now() + 400
    await nextTick()
    scroller.value?.scrollTo({ top: scrollTop.value })
    const slides = scroller.value?.querySelectorAll('.slide[data-paper]') || []
    slides.forEach((s) => s.classList.remove('active'))
    const idx = Math.round(scrollTop.value / Math.max(1, scroller.value!.clientHeight))
    ;(slides[Math.min(slides.length - 1, Math.max(0, idx))] as HTMLElement | undefined)?.classList.add(
      'active',
    )
    activeIndex.value = idx
  }
  await nextTick()
  observeSlides()
})

onUnmounted(() => {
  window.removeEventListener('keydown', onKey)
  observer?.disconnect()
  observer = null
  if (scroller.value) scrollTop.value = scroller.value.scrollTop
})
</script>

<template>
  <div class="feed-wrap">
    <div ref="scroller" class="feed" @scroll="onScroll">
      <section v-for="card in cards" :key="card.id" class="slide" :data-paper="card.id">
        <PaperCard
          :card="card"
          fullscreen
          :folders="folders"
          :ai-ready="aiReady"
          @changed="updateCard"
        />
      </section>

      <section v-if="loading" class="slide end">
        <p class="mono">&gt; 加载更多论文…</p>
      </section>
      <section v-else-if="message" class="slide end">
        <p class="mono">&gt; {{ message }}</p>
        <button v-if="!cards.length" class="btn primary" @click="syncNow">立即同步</button>
      </section>
    </div>
    <button class="refresh-fab" :disabled="loading" title="换一批新论文（r）" @click="doRefresh">
      ↻ 刷新
    </button>
  </div>
</template>

<style scoped>
.feed-wrap {
  position: relative;
}
.feed {
  height: calc(100vh - 56px);
  overflow-y: auto;
  scroll-snap-type: y proximity;
  scroll-behavior: smooth;
  background: var(--bg);
}
.slide {
  scroll-snap-align: start;
  min-height: calc(100vh - 56px);
  display: flex;
  flex-direction: column;
}
.slide :deep(.card) {
  flex: 1;
}
.slide.end {
  align-items: center;
  justify-content: center;
  gap: 14px;
  min-height: 40vh;
}
.refresh-fab {
  position: fixed;
  right: 22px;
  bottom: 22px;
  border: 1px solid var(--line-strong);
  background: var(--bg-card);
  color: var(--ink-2);
  border-radius: 999px;
  padding: 8px 16px;
  font-size: 13px;
  box-shadow: var(--shadow);
  z-index: 40;
}
.refresh-fab:hover {
  border-color: var(--accent);
  color: var(--accent);
}
.refresh-fab:disabled {
  opacity: 0.5;
}
</style>
