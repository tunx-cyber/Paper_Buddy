<script setup lang="ts">
import { onUnmounted, ref, watch } from 'vue'
import type { AiKind } from '../stores/paperState'

const props = defineProps<{
  tab: AiKind
  loading: boolean
  status: string
  html: string
  streaming: boolean
}>()

// 等待首个 token 时显示已用时间，避免看起来卡住
const elapsed = ref(0)
let timer: number | null = null
let startedAt = 0

function stopTimer() {
  if (timer !== null) {
    clearInterval(timer)
    timer = null
  }
}

watch(
  () => props.loading || !props.html,
  (waiting) => {
    if (waiting) {
      if (timer === null) {
        startedAt = Date.now()
        elapsed.value = 0
        timer = window.setInterval(() => {
          elapsed.value = Math.floor((Date.now() - startedAt) / 1000)
        }, 1000)
      }
    } else {
      stopTimer()
    }
  },
  { immediate: true },
)

onUnmounted(stopTimer)
</script>

<template>
  <div class="ai-panel">
    <div v-if="loading || (!html && status)" class="mono ai-loading">
      &gt; {{ status || (tab === 'glance' ? '正在解读…' : '正在分析实验数据…') }}
      <span v-if="elapsed > 0" class="elapsed">（已用时 {{ elapsed }}s）</span>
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
