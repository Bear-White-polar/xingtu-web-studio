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
        :curves="curves"
        :transform="transform"
        :crop="crop"
        :text-overlay="textOverlay"
        :watermark="watermark"
        :active-tool="activeTool"
        @file-select="setImage"
        @canvas-ready="setCanvasRef"
        @push-history="pushHistory"
      />
      <PropertyPanel
        :active-tool="activeTool"
        :filters="filters"
        :curves="curves"
        :transform="transform"
        :crop="crop"
        :text-overlay="textOverlay"
        :watermark="watermark"
        @reset-filters="resetFilters"
        @push-history="pushHistory"
        @apply-crop="applyCrop"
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
  activeTool, filters, curves, transform, crop, textOverlay, watermark,
  originalImageData, originalBitmap,
  setCanvasRef, setImage, setImageFromBlob, pushHistory, undo, redo,
  resetFilters, resetAll, exportCurrentBlob,
} = useEditorState()

function applyCrop() {
  // 以当前预览 canvas 结果为新原图
  const canvas = document.querySelector('.preview-canvas')
  if (!canvas) return
  const off = document.createElement('canvas')
  off.width = canvas.width; off.height = canvas.height
  off.getContext('2d').drawImage(canvas, 0, 0)
  const newData = off.getContext('2d').getImageData(0, 0, canvas.width, canvas.height)
  originalImageData.value = newData
  originalBitmap.value = off
  crop.enabled = false
  crop.x = 0; crop.y = 0; crop.w = canvas.width; crop.h = canvas.height
  pushHistory('apply-crop')
}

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
    await setImageFromBlob(outBlob)
    pushHistory(type)
  } catch (e) {
    alert('处理失败：' + e.message)
  } finally {
    loading.value = false
  }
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