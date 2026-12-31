import { reactive } from 'vue'
import { api, paperPayload, type Card } from '../api'

export type AiKind = 'glance' | 'credibility'

export interface AiState {
  tab: AiKind | null
  results: Partial<Record<AiKind, string>>
  status: string
  loading: AiKind | null
  error: string
  streaming: boolean
}

/**
 * 论文级 UI 状态（模块级，不随页面切换销毁）：
 * - AI 解读/实验可靠性 的流式状态与结果
 * - 摘要翻译结果与进行中状态
 * 这样在推送页发起 AI 后切到搜索/库/状态，生成过程不会中断；切回后能看到结果。
 */
const aiStates = reactive<Record<string, AiState>>({})
const zhMap = reactive<Record<string, string>>({})
const translating = reactive<Record<string, boolean>>({})
const translateErrors = reactive<Record<string, string>>({})
const controllers = new Map<string, AbortController>()

function ensureAi(id: string): AiState {
  if (!aiStates[id]) {
    aiStates[id] = {
      tab: null,
      results: {},
      status: '',
      loading: null,
      error: '',
      streaming: false,
    }
  }
  return aiStates[id]
}

export function getAiState(id: string): AiState | null {
  return aiStates[id] ?? null
}

export function getTranslation(id: string): string | null {
  return zhMap[id] ?? null
}

export function isTranslating(id: string): boolean {
  return Boolean(translating[id])
}

export function getTranslateError(id: string): string {
  return translateErrors[id] || ''
}

export function closeAi(id: string) {
  const ctrl = controllers.get(id)
  if (ctrl) {
    ctrl.abort()
    controllers.delete(id)
  }
  const st = aiStates[id]
  if (st) {
    st.loading = null
    st.status = ''
    st.streaming = false
    st.tab = null
  }
}

export async function toggleAnalyze(card: Card, kind: AiKind) {
  const id = card.id
  const st = ensureAi(id)
  if (st.tab === kind) {
    closeAi(id)
    return
  }
  // 切换 tab：中断另一项的进行中请求
  const prev = controllers.get(id)
  if (prev) {
    prev.abort()
    controllers.delete(id)
  }
  st.tab = kind
  st.status = ''
  st.loading = null
  st.error = ''
  if (st.results[kind]) return

  st.loading = kind
  const ctrl = new AbortController()
  controllers.set(id, ctrl)

  let acc = ''
  let lastRender = 0
  let timer: number | null = null
  const flush = () => {
    st.results[kind] = acc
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
  const clearTimer = () => {
    if (timer !== null) {
      clearTimeout(timer)
      timer = null
    }
  }

  await api.analyzeStream(
    id,
    kind,
    paperPayload(card),
    {
      onStatus: (t) => {
        if (controllers.get(id) === ctrl) st.status = t
      },
      onDelta: (t) => {
        if (controllers.get(id) !== ctrl) return
        acc += t
        if (st.loading) st.loading = null
        st.streaming = true
        schedule()
      },
      onDone: (cached) => {
        if (controllers.get(id) !== ctrl) return
        clearTimer()
        flush()
        st.status = ''
        st.loading = null
        st.streaming = false
        controllers.delete(id)
        if (!cached) api.event(id, 'ai', paperPayload(card)).catch(() => {})
      },
      onError: (t) => {
        if (controllers.get(id) !== ctrl) return
        clearTimer()
        st.error = t
        st.loading = null
        st.status = ''
        st.streaming = false
        controllers.delete(id)
        if (!acc) st.tab = null
        else flush()
      },
    },
    ctrl.signal,
  )
  if (st.loading === kind) st.loading = null
  st.streaming = false
}

export async function translateAbstract(card: Card): Promise<void> {
  const id = card.id
  if (zhMap[id] || card.abstract_zh || translating[id]) return
  translating[id] = true
  translateErrors[id] = ''
  try {
    const r = await api.translate(id, undefined, paperPayload(card))
    zhMap[id] = r.text
  } catch (e) {
    translateErrors[id] = (e as Error).message
  } finally {
    translating[id] = false
  }
}
