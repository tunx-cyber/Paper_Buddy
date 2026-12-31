import { post, put, request, streamSSE } from './http'
import type {
  Card,
  FeedResponse,
  Folder,
  PaperPayload,
  SearchResponse,
  Status,
  StreamHandlers,
} from './types'

export * from './types'

const enc = encodeURIComponent

/** 从卡片提取请求需要的最小论文数据 */
export function paperPayload(c: Card): PaperPayload {
  return {
    id: c.id,
    title: c.title,
    abstract: c.abstract,
    abstract_clean: c.abstract_clean,
    authors: c.authors,
    categories: c.categories,
    primary_category: c.primary_category,
    comment: c.comment,
    url: c.url,
    pdf_url: c.pdf_url,
    published_at: c.published_at,
    updated_at: c.updated_at,
    source: c.source,
    venue: c.venue,
  }
}

export const api = {
  // ---- 系统 ----
  status: () => request<Status>('/api/status'),
  settings: () => request<Record<string, unknown>>('/api/settings'),
  saveLlmSettings: (body: {
    api_key?: string
    base_url?: string
    model?: string
    reasoning_model?: string
  }) => put<{ updated: string[]; ai_ready: boolean }>('/api/settings/llm', body),
  saveSourceSettings: (body: {
    arxiv_categories?: string
    venues?: string
    feed_window_days?: number
    source_cache_minutes?: number
  }) =>
    put<{
      updated: string[]
      categories: string[]
      venues: string[]
      feed_window_days: number
      source_cache_minutes: number
    }>('/api/settings/sources', body),
  saveDataDir: (path: string, migrate: boolean) =>
    put<{ changed: boolean; data_dir: string; requires_restart: boolean }>(
      '/api/settings/data-dir',
      { path, migrate },
    ),
  clearCache: (what: 'all' | 'figures' | 'pdfs') =>
    post<{ figures: number; pdfs: number }>('/api/system/clear-cache', { what }),
  quitApp: () => post<{ ok: boolean }>('/api/system/quit'),

  // ---- 推送流 / 行为 ----
  feed: (n = 6) => request<FeedResponse>(`/api/feed?n=${n}`),
  event: (paperId: string, kind: string, paper?: PaperPayload) =>
    post('/api/events', { paper_id: paperId, kind, paper }),
  resetSeen: () => post('/api/seen/reset'),

  // ---- 论文 ----
  paper: (paperId: string) => request<Card>(`/api/papers/${enc(paperId)}`),
  note: (paperId: string, note: string, paper?: PaperPayload) =>
    post(`/api/papers/${enc(paperId)}/note`, { note, paper }),

  // ---- 搜索 ----
  search: (q: string, limit = 20, offset = 0, online = false) =>
    request<SearchResponse>(
      `/api/search?q=${enc(q)}&limit=${limit}&offset=${offset}&online=${online}`,
    ),

  // ---- AI ----
  translate: (paperId?: string, text?: string, paper?: PaperPayload) =>
    post<{ text: string; cached?: boolean }>('/api/ai/translate', {
      paper_id: paperId,
      text,
      lang: 'zh',
      paper,
    }),
  analyze: (paperId: string, kind: 'glance' | 'credibility', paper?: PaperPayload) =>
    post<{ result: string; cached: boolean }>('/api/ai/analyze', { paper_id: paperId, kind, paper }),
  analyzeStream: (
    paperId: string,
    kind: 'glance' | 'credibility',
    paper: PaperPayload | undefined,
    handlers: StreamHandlers,
    signal?: AbortSignal,
  ) =>
    streamSSE(
      '/api/ai/analyze/stream',
      { paper_id: paperId, kind, paper },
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
  addToFolder: (fid: number, paperId: string, paper?: PaperPayload) =>
    post(`/api/folders/${fid}/papers`, { paper_id: paperId, paper }),
  removeFromFolder: (fid: number, paperId: string) =>
    request(`/api/folders/${fid}/papers/${enc(paperId)}`, { method: 'DELETE' }),

  // ---- 个人库 / 导出 ----
  library: (kind: string) => request<{ cards: Card[] }>(`/api/library?kind=${enc(kind)}`),
  exportUrl: (kind: string, format: 'bibtex' | 'markdown' | 'json') =>
    `/api/export?kind=${enc(kind)}&format=${format}`,
}
