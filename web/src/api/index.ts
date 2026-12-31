import { post, request, streamSSE } from './http'
import type {
  Card,
  FeedResponse,
  Folder,
  SearchResponse,
  Status,
  StreamHandlers,
} from './types'

export * from './types'

const enc = encodeURIComponent

export const api = {
  // ---- 系统 ----
  status: () => request<Status>('/api/status'),
  sync: () => post<{ ok: boolean }>('/api/sync'),
  settings: () => request<Record<string, unknown>>('/api/settings'),

  // ---- 推送流 / 行为 ----
  feed: (n = 6) => request<FeedResponse>(`/api/feed?n=${n}`),
  event: (paperId: string, kind: string) => post('/api/events', { paper_id: paperId, kind }),
  resetSeen: () => post('/api/seen/reset'),

  // ---- 论文 ----
  paper: (paperId: string) => request<Card>(`/api/papers/${enc(paperId)}`),
  note: (paperId: string, note: string) =>
    post(`/api/papers/${enc(paperId)}/note`, { note }),

  // ---- 搜索 ----
  search: (q: string, limit = 20, offset = 0, online = false) =>
    request<SearchResponse>(
      `/api/search?q=${enc(q)}&limit=${limit}&offset=${offset}&online=${online}`,
    ),

  // ---- AI ----
  translate: (paperId?: string, text?: string) =>
    post<{ text: string; cached?: boolean }>('/api/ai/translate', {
      paper_id: paperId,
      text,
      lang: 'zh',
    }),
  analyze: (paperId: string, kind: 'glance' | 'credibility') =>
    post<{ result: string; cached: boolean }>('/api/ai/analyze', { paper_id: paperId, kind }),
  analyzeStream: (
    paperId: string,
    kind: 'glance' | 'credibility',
    handlers: StreamHandlers,
    signal?: AbortSignal,
  ) =>
    streamSSE(
      '/api/ai/analyze/stream',
      { paper_id: paperId, kind },
      (ev) => {
        if (ev.type === 'status') handlers.onStatus?.(ev.text as string)
        else if (ev.type === 'delta') handlers.onDelta?.(ev.text as string)
        else if (ev.type === 'done') handlers.onDone?.(Boolean(ev.cached))
        else if (ev.type === 'error') handlers.onError?.(ev.text as string)
      },
      signal,
    ).catch((e) => {
      if ((e as Error).name === 'AbortError') return
      handlers.onError?.((e as Error).message)
    }),

  // ---- 文件夹 ----
  folders: () => request<{ folders: Folder[] }>('/api/folders'),
  createFolder: (name: string) => post<Folder>('/api/folders', { name }),
  deleteFolder: (id: number) => request(`/api/folders/${id}`, { method: 'DELETE' }),
  addToFolder: (fid: number, paperId: string) =>
    post(`/api/folders/${fid}/papers`, { paper_id: paperId }),
  removeFromFolder: (fid: number, paperId: string) =>
    request(`/api/folders/${fid}/papers/${enc(paperId)}`, { method: 'DELETE' }),

  // ---- 个人库 / 导出 ----
  library: (kind: string) => request<{ cards: Card[] }>(`/api/library?kind=${enc(kind)}`),
  exportUrl: (kind: string, format: 'bibtex' | 'markdown' | 'json') =>
    `/api/export?kind=${enc(kind)}&format=${format}`,
}
