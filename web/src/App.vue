<script setup lang="ts">
import { defineAsyncComponent } from 'vue'
import AppHeader from './components/AppHeader.vue'
import { readerPaper } from './stores/reader'

// 按需加载：pdf.js 体积较大，只在打开阅读器时下载
const PdfReader = defineAsyncComponent(() => import('./components/PdfReader.vue'))
</script>

<template>
  <AppHeader />
  <router-view />
  <PdfReader v-if="readerPaper" />
</template>
