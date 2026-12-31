<script setup lang="ts">
import type { Folder, FolderRef } from '../api'

defineProps<{
  folders?: Folder[]
  selected: FolderRef[]
}>()
const emit = defineEmits<{ (e: 'toggle', folder: Folder): void }>()
</script>

<template>
  <div class="folder-menu">
    <p v-if="!folders || !folders.length" class="mono">还没有文件夹，去「库」创建</p>
    <label v-for="f in folders || []" :key="f.id" class="folder-item">
      <input
        type="checkbox"
        :checked="selected.some((x) => x.id === f.id)"
        @change="emit('toggle', f)"
      />
      {{ f.name }}
    </label>
  </div>
</template>

<style scoped>
.folder-menu {
  position: absolute;
  right: 0;
  top: calc(100% + 6px);
  background: var(--bg-card);
  border: 1px solid var(--line-strong);
  border-radius: 10px;
  padding: 10px 14px;
  min-width: 180px;
  z-index: 10;
  box-shadow: var(--shadow);
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.folder-item {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 14px;
  cursor: pointer;
}
</style>
