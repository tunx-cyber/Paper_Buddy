<script setup lang="ts">
import type { AiKind } from '../composables/useAiAnalysis'

defineProps<{
  tab: AiKind
  loading: boolean
  status: string
  html: string
  streaming: boolean
}>()
</script>

<template>
  <div class="ai-panel">
    <div v-if="loading || (!html && status)" class="mono ai-loading">
      &gt; {{ status || (tab === 'glance' ? '正在解读…' : '正在分析实验数据…') }}
    </div>
    <div v-if="html" class="markdown" :class="{ streaming }" v-html="html" />
    <div v-if="status && html" class="mono ai-status">&gt; {{ status }}</div>
    <p v-if="tab === 'credibility'" class="disclaimer mono">
      以上为 AI 基于论文全文的推断，仅供参考，不构成事实指控。
    </p>
  </div>
</template>

<style scoped>
.ai-panel {
  margin-top: 12px;
  background: var(--bg-soft);
  border: 1px solid var(--line);
  border-radius: 10px;
  padding: 14px 18px;
}
.ai-loading {
  padding: 6px 0;
}
.disclaimer {
  margin-top: 10px;
  color: var(--ink-3);
}
.ai-status {
  margin-top: 8px;
  color: var(--accent-hover);
}
</style>
