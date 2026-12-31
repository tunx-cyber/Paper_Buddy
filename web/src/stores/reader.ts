import { ref } from 'vue'
import type { Card } from '../api'

/** 全局内置 PDF 阅读器状态：任意页面打开论文 PDF，不跳转浏览器。 */
export const readerPaper = ref<Card | null>(null)

export function openPdf(card: Card) {
  readerPaper.value = card
}

export function closeReader() {
  readerPaper.value = null
}
