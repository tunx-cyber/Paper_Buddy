import { onUnmounted, ref } from 'vue'
import { api, paperPayload, type Card } from '../api'

export type AiKind = 'glance' | 'credibility'

/**
 * 管理单篇论文的流式 AI 分析状态：切换 tab、累积 delta（约 70ms 节流刷新）、中断、错误处理。
 */
export function useAiAnalysis(getCard: () => Card, onChanged: (card: Card) => void) {
  const tab = ref<AiKind | null>(null)
  const results = ref<Partial<Record<AiKind, string>>>({})
  const status = ref('')
  const loading = ref<AiKind | null>(null)
  const error = ref('')

  let abort: AbortController | null = null
  let timer: number | null = null

  function clearTimer() {
    if (timer !== null) {
      clearTimeout(timer)
      timer = null
    }
  }

  function close() {
    abort?.abort()
    abort = null
    clearTimer()
    loading.value = null
    status.value = ''
    tab.value = null
  }

  async function analyze(kind: AiKind) {
    if (tab.value === kind) {
      close()
      return
    }
    abort?.abort()
    abort = null
    clearTimer()
    tab.value = kind
    status.value = ''
    loading.value = null
    if (results.value[kind]) return

    error.value = ''
    loading.value = kind
    const card = getCard()
    const cardId = card.id
    const ctrl = new AbortController()
    abort = ctrl

    let acc = ''
    let lastRender = 0
    const flush = () => {
      results.value[kind] = acc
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
      cardId,
      kind,
      paperPayload(card),
      {
        onStatus: (t) => (status.value = t),
        onDelta: (t) => {
          if (abort !== ctrl) return
          acc += t
          if (loading.value) loading.value = null
          schedule()
        },
        onDone: (cached) => {
          if (abort !== ctrl) return
          clearTimer()
          flush()
          status.value = ''
          loading.value = null
          abort = null
          const card = getCard()
          if (kind === 'glance') card.has_glance = true
          else card.has_credibility = true
          onChanged({ ...card })
          if (!cached) api.event(cardId, 'ai').catch(() => {})
        },
        onError: (t) => {
          if (abort !== ctrl) return
          clearTimer()
          error.value = t
          loading.value = null
          status.value = ''
          abort = null
          if (!acc) tab.value = null
          else flush()
        },
      },
      ctrl.signal,
    )
    if (loading.value === kind) loading.value = null
  }

  onUnmounted(() => abort?.abort())

  return { tab, results, status, loading, error, analyze, close }
}
