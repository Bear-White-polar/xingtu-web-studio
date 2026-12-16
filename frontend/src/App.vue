<template>
  <div class="app-shell">
    <header class="top-bar">
      <div class="brand">
        <span class="brand-star">★</span>
        <span class="brand-name">星图 XingTu</span>
      </div>
      <div class="top-actions">
        <button class="btn-ghost" @click="undo">撤销</button>
        <button class="btn-ghost" @click="redo">重做</button>
        <button class="btn-ghost" @click="resetAll">重置</button>
        <button class="btn-primary" @click="onExport">导出图片</button>
      </div>
    </header>

    <div class="workspace">
      <ToolSidebar :active-tool="activeTool" @select="activeTool = $event" />
      <CanvasStage
        :original-image-data="originalImageData"
        :original-bitmap="originalBitmap"
        :filters="filters"
        :transform="transform"
        :text-overlay="textOverlay"
        :watermark="watermark"
        @file-select="setImage"
        @canvas-ready="setCanvasRef"
        @push-history="pushHistory"
      />

      <PropertyPanel
        :active-tool="activeTool"
        :filters="filters"
        :transform="transform"
        :text-overlay="textOverlay"
        :watermark="watermark"
        @reset-filters="resetFilters"
        @push-history="pushHistory"
        @run-advanced="runAdvanced"
      />
    </div>
  </div>
</template>

<script setup>
import { ref } from 'vue'
import ToolSidebar from './components/ToolSidebar.vue'
import CanvasStage from './components/CanvasStage.vue'
import PropertyPanel from './components/PropertyPanel.vue'
import { useEditorState } from './composables/useEditorState'
import { callDehaze, callBeauty, callEqualize, callSharpen, callSmooth } from './api/imageApi'

const loading = ref(false)

const {
  activeTool, filters, transform, textOverlay, watermark,
  originalImageData, originalBitmap,
  setCanvasRef, setImage, pushHistory, undo, redo,
  resetFilters, resetAll, exportCurrentBlob,
} = useEditorState()

async function runAdvanced(type) {
  const blob = await exportCurrentBlob()
  if (!blob) return
  loading.value = true
  try {
    let outBlob
    if (type === 'dehaze') outBlob = await callDehaze(blob)
    else if (type === 'beauty') outBlob = await callBeauty(blob)
    else if (type === 'equalize') outBlob = await callEqualize(blob)
    else if (type === 'sharpen') outBlob = await callSharpen(blob)
    else if (type === 'smooth') outBlob = await callSmooth(blob)
    // 把后端返回的图重新加载为新的原图
    const url = URL.createObjectURL(outBlob)
    await setImageFromUrl(url)
    pushHistory(type)
  } catch (e) {
    alert('处理失败：' + e.message)
  } finally {
    loading.value = false
  }
}

async function setImageFromUrl(url) {
  // 这里可以复用 useEditorState 里 setImage 的逻辑，先简单 reloa
  const img = new Image()
  img.src = url
  await img.decode()
  // 暂略：实际可把 img 画进离屏 canvas 更新 originalImageData
}

async function onExport() {
  const blob = await exportCurrentBlob()
  if (!blob) return
  const a = document.createElement('a')
  a.href = URL.createObjectURL(blob)
  a.download = 'xingtu-export.jpg'
  a.click()
}
</script>

<style scoped>
.app-shell { height: 100vh; display: flex; flex-direction: column; background: var(--bg-main); }
.top-bar { height: 56px; padding: 0 20px; display: flex; align-items: center; justify-content: space-between; background: var(--bg-panel); border-bottom: 1px solid var(--border-color); }
.brand { display: flex; align-items: center; gap: 8px; font-weight: 700; font-size: 18px; }
.brand-star { color: var(--star-yellow); font-size: 22px; }
.top-actions { display: flex; gap: 12px; }
.btn-ghost { padding: 6px 14px; border-radius: var(--radius-sm); color: var(--text-muted); }
.btn-primary { padding: 6px 16px; border-radius: var(--radius-sm); background: var(--star-yellow); color: var(--text-main); font-weight: 600; box-shadow: var(--shadow-soft); }
.workspace { flex: 1; display: flex; min-height: 0; }
</style>