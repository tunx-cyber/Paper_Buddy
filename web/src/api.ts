export interface FolderRef {
  id: number
  name: string
}

export interface Card {
  id: string
  source: string
  title: string
  abstract: string
  abstract_clean: string
  abstract_zh: string | null
  authors: string[]
  categories: string[]
  primary_category: string | null
  comment: string | null
  url: string
  pdf_url: string
  published_at: string
  updated_at: string
  figure: string | null
  liked: boolean
  saved: boolean
  hidden: boolean
  note: string | null
  folders: FolderRef[]
  has_glance: boolean
  has_credibility: boolean
  reason: string | null
}

export interface Status {
  papers: number
  latest_published: string | null
  categories: string[]
  window_days: number
  ai_enabled: boolean
  ai_ready: boolean
  llm_model: string
  sync: { running: boolean; fetched: number; new: number; updated: number; message: string }
}

export interface Folder {
  id: number
  name: string
  count: number
}

async function request<T>(url: string, init?: RequestInit): Promise<T> {
  const r = await fetch(url, {
    headers: { 'Content-Type': 'application/json' },
    ...init,
  })
  if (!r.ok) {
    let detail = r.statusText
    try {
      const j = await r.json()
      detail = j.detail || detail
    } catch {
      /* ignore */
    }
    throw new Error(detail)
  }
  return r.json() as Promise<T>
}

const post = <T>(url: string, body?: unknown) =>
  request<T>(url, { method: 'POST', body: body === undefined ? undefined : JSON.stringify(body) })

export interface StreamHandlers {
  onStatus?: (text: string) => void
  onDelta?: (text: string) => void
  onDone?: (cached: boolean) => void
  onError?: (text: string) => void
}

/** 流式 AI 分析（SSE over fetch） */
async function analyzeStream(
  paperId: string,
  kind: 'glance' | 'credibility',
  handlers: StreamHandlers,
  signal?: AbortSignal,
): Promise<void> {
  const r = await fetch('/api/ai/analyze/stream', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ paper_id: paperId, kind }),
    signal,
  })
  if (!r.ok || !r.body) {
    let detail = r.statusText
    try {
      const j = await r.json()
      detail = j.detail || detail
    } catch {
      /* ignore */
    }
    handlers.onError?.(detail)
    return
  }
  const reader = r.body.getReader()
  const decoder = new TextDecoder()
  let buf = ''
  const handle = (block: string) => {
    for (const line of block.split('\n')) {
      if (!line.startsWith('data:')) continue
      const payload = line.slice(5).trim()
      if (!payload) continue
      try {
        const ev = JSON.parse(payload)
        if (ev.type === 'status') handlers.onStatus?.(ev.text)
        else if (ev.type === 'delta') handlers.onDelta?.(ev.text)
        else if (ev.type === 'done') handlers.onDone?.(Boolean(ev.cached))
        else if (ev.type === 'error') handlers.onError?.(ev.text)
      } catch {
        /* ignore malformed chunk */
      }
    }
  }
  try {
    for (;;) {
      const { done, value } = await reader.read()
      if (done) break
      buf += decoder.decode(value, { stream: true })
      let idx: number
      while ((idx = buf.indexOf('\n\n')) >= 0) {
        handle(buf.slice(0, idx))
        buf = buf.slice(idx + 2)
      }
    }
    if (buf.trim()) handle(buf)
  } catch (e) {
    if ((e as Error).name === 'AbortError') return
    handlers.onError?.((e as Error).message)
  }
}

export const api = {
  status: () => request<Status>('/api/status'),
  sync: () => post('/api/sync'),
  feed: (n = 6) => request<{ cards: Card[]; message: string }>(`/api/feed?n=${n}`),
  search: (q: string, limit = 20, offset = 0, online = false) =>
    request<{ cards: Card[]; total: number; has_more: boolean; source: string; notice?: string }>(
      `/api/search?q=${encodeURIComponent(q)}&limit=${limit}&offset=${offset}&online=${online}`,
    ),
  library: (kind: string) =>
    request<{ cards: Card[] }>(`/api/library?kind=${encodeURIComponent(kind)}`),
  folders: () => request<{ folders: Folder[] }>('/api/folders'),
  createFolder: (name: string) => post<Folder>('/api/folders', { name }),
  deleteFolder: (id: number) => request(`/api/folders/${id}`, { method: 'DELETE' }),
  addToFolder: (fid: number, paperId: string) =>
    post(`/api/folders/${fid}/papers`, { paper_id: paperId }),
  removeFromFolder: (fid: number, paperId: string) =>
    request(`/api/folders/${fid}/papers/${encodeURIComponent(paperId)}`, { method: 'DELETE' }),
  event: (paperId: string, kind: string) => post('/api/events', { paper_id: paperId, kind }),
  note: (paperId: string, note: string) =>
    post(`/api/papers/${encodeURIComponent(paperId)}/note`, { note }),
  translate: (paperId?: string, text?: string) =>
    post<{ text: string; cached?: boolean }>('/api/ai/translate', {
      paper_id: paperId,
      text,
      lang: 'zh',
    }),
  analyze: (paperId: string, kind: 'glance' | 'credibility') =>
    post<{ result: string; cached: boolean }>('/api/ai/analyze', { paper_id: paperId, kind }),
  analyzeStream,
  resetSeen: () => post('/api/seen/reset'),
}
