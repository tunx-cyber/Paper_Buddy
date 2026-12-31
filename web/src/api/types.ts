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
