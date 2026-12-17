<template>
  <aside class="sidebar">
    <button v-for="item in tools" :key="item.key" class="tool-item"
            :class="{ active: activeTool === item.key }" @click="$emit('select', item.key)">
      <component :is="item.icon" :size="22" />
      <span class="label">{{ item.label }}</span>
    </button>
  </aside>
</template>

<script setup>
import { Upload, SlidersHorizontal, Crop, Type, Stamp, Sparkles, Undo2, Redo2 } from '@lucide/vue'
defineProps({ activeTool: String })
defineEmits(['select', 'undo', 'redo'])
const tools = [
  { key: 'upload', label: '上传', icon: Upload },
  { key: 'adjust', label: '调色', icon: SlidersHorizontal },
  { key: 'crop', label: '裁剪', icon: Crop },
  { key: 'text', label: '文字', icon: Type },
  { key: 'watermark', label: '水印', icon: Stamp },
  { key: 'advanced', label: '高级', icon: Sparkles },
]
</script>

<style scoped>
.sidebar { width: 84px; background: var(--bg-panel); border-right: 1px solid var(--border-color); padding: 12px 0; display: flex; flex-direction: column; gap: 8px; }
.tool-item { display: flex; flex-direction: column; align-items: center; gap: 4px; padding: 8px 0; font-size: 12px; color: var(--text-muted); cursor: pointer; }
.tool-item.active { color: var(--text-main); font-weight: 600; }
.tool-item.active svg { color: var(--star-yellow); }
.label { font-size: 12px; }
</style>