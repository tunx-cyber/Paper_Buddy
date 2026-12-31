export interface FolderRef {
  id: number
  name: string
}

export interface Card {
  id: string
  source: string
  venue?: string | null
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
  venues: string[]
  feed_window_days: number
  ai_enabled: boolean
  ai_ready: boolean
  llm_model: string
  cache_size: number
  desktop: boolean
}

/** 请求里附带的最小论文数据（用于把在线卡片按需落库） */
export type PaperPayload = Pick<
  Card,
  | 'id'
  | 'title'
  | 'abstract'
  | 'abstract_clean'
  | 'authors'
  | 'categories'
  | 'primary_category'
  | 'comment'
  | 'url'
  | 'pdf_url'
  | 'published_at'
  | 'updated_at'
  | 'source'
  | 'venue'
>

export interface Folder {
  id: number
  name: string
  count: number
}

export interface FeedResponse {
  cards: Card[]
  message: string
}

export interface SearchResponse {
  cards: Card[]
  total: number
  has_more: boolean
  source: string
  notice?: string
}

export interface StreamHandlers {
  onStatus?: (text: string) => void
  onDelta?: (text: string) => void
  onDone?: (cached: boolean) => void
  onError?: (text: string) => void
}
