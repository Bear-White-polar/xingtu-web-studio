<template>
  <div class="app-shell">
    <header class="top-bar">
      <div class="brand">
        <span class="brand-star">★</span>
        <span class="brand-name">星图 XingTu</span>
        <span v-if="hasModified && !hasExported" class="unsaved-dot" title="有未导出的修改" />
      </div>

      <div class="top-actions">
        <input ref="topFileInput" type="file" accept="image/*" class="hidden-input" @change="onTopFileChange" />
        <button class="btn-ghost" @click="onImportClick">导入新图</button>
        <button class="btn-ghost" @click="onRestore">还原原图</button>
        <button class="btn-ghost" @click="undo">撤销</button>
        <button class="btn-ghost" @click="redo">重做</button>
        <button class="btn-primary" @click="onExport">
          {{ hasExported ? '再次导出' : '导出图片' }}
        </button>
      </div>
    </header>

    <div class="workspace">
      <ToolSidebar :active-tool="activeTool" @select="activeTool = $event" />
      <CanvasStage
        ref="canvasStageRef"
        :original-image-data="originalImageData"
        :original-bitmap="originalBitmap"
        :filters="filters"
        :curve-points="curvePoints"
        :transform="transform"
        :crop="crop"
        :text-items="textItems"
        :active-tool="activeTool"
        @file-select="setImage"
        @canvas-ready="setCanvasRef"
        @push-history="pushHistory"
      />
      <PropertyPanel
        :active-tool="activeTool"
        :filters="filters"
        :curve-points="curvePoints"
        :transform="transform"
        :crop="crop"
        :text-items="textItems"
        :beauty="beauty"
        :advanced="advanced"
        :active-advanced-type="activeAdvancedType"
        :loading="loading"
        @reset-filters="resetFilters"
        @push-history="pushHistory"
        @apply-crop="applyCrop"
        @toggle-crop="toggleCrop"
        @run-advanced="runAdvanced"
        @update-curve-points="curvePoints = $event"
        @add-text="addTextItem()"
        @remove-text="removeTextItem"
      />
    </div>
  </div>
</template>

<script setup>
import { ref, onMounted, onBeforeUnmount } from 'vue'
import ToolSidebar from './components/ToolSidebar.vue'
import CanvasStage from './components/CanvasStage.vue'
import PropertyPanel from './components/PropertyPanel.vue'
import { useEditorState } from './composables/useEditorState'
import { callDehaze, callBeauty, callEqualize, callSharpen, callSmooth, callWatermark } from './api/imageApi'
const loading = ref(false)
const topFileInput = ref(null)
const canvasStageRef = ref(null)

const {
  activeTool, filters, curvePoints, transform, crop, textItems, beauty,
  advanced, activeAdvancedType, advancedBaseBlob,
  originalImageData, originalBitmap, hasModified, hasExported,
  setCanvasRef, setImage, setImageFromBlob, applyCroppedData,
  addTextItem, removeTextItem,
  pushHistory, undo, redo, resetFilters, resetAll,
} = useEditorState()

function onImportClick() {
  if (hasModified.value && !hasExported.value) {
    if (!confirm('当前有未导出的修改，确定要导入新图片并丢弃当前修改吗？')) return
  }
  topFileInput.value.click()
}

function onTopFileChange(e) {
  const file = e.target.files?.[0]
  if (file) setImage(file)
  e.target.value = ''
}

function onRestore() {
  if (!confirm('确定要还原到刚上传时的原图状态吗？')) return
  resetAll()
}

function applyCrop() {
  const data = canvasStageRef.value?.getCroppedImageData()
  if (!data) return
  applyCroppedData(data)
  pushHistory('apply-crop', { keepImage: true })
}

function toggleCrop() {
  if (!crop.enabled) {
    const data = canvasStageRef.value?.getCroppedImageData()
    // 如果还没有裁剪框尺寸，先同步为当前画布尺寸
    if (data) {
      crop.x = 0
      crop.y = 0
      crop.w = data.width
      crop.h = data.height
    }
  }
  crop.enabled = !crop.enabled
}

function getCurrentBlob(canvas) {
  return new Promise(resolve => canvas.toBlob(resolve, 'image/jpeg', 0.92))
}

async function runAdvanced(type) {
  const canvas = document.querySelector('.preview-canvas')
  if (!canvas) return

  // 第二下点同一个高级按钮：取消，恢复基底
  if (activeAdvancedType.value === type && advancedBaseBlob.value) {
    await setImageFromBlob(advancedBaseBlob.value)
    activeAdvancedType.value = null
    advancedBaseBlob.value = null
    pushHistory(`cancel-${type}`, { keepImage: true })
    return
  }

  // 拿基底：没有激活的高级功能时抓当前画布；已有则沿用基底，避免叠加
  let baseBlob = advancedBaseBlob.value
  if (!baseBlob) {
    baseBlob = await getCurrentBlob(canvas)
    if (!baseBlob) return
    advancedBaseBlob.value = baseBlob
  }

  loading.value = true
  try {
    let outBlob
    if (type === 'beauty') {
      const result = await callBeauty(baseBlob, beauty.smoothLevel)
      outBlob = result.blob
      if (!result.faceDetected) alert('未检测到人脸，已返回原图')
    } else if (type === 'dehaze') {
      outBlob = await callDehaze(baseBlob, advanced.dehazeStrength)
    } else if (type === 'sharpen') {
      outBlob = await callSharpen(baseBlob, advanced.sharpenAmount)
    } else if (type === 'smooth') {
      outBlob = await callSmooth(baseBlob, advanced.smoothLevel)
    } else if (type === 'equalize') {
      outBlob = await callEqualize(baseBlob)
    } else {
      return
    }

    // 高级结果统一自动加固定水印
    outBlob = await callWatermark(outBlob)

    await setImageFromBlob(outBlob)
    activeAdvancedType.value = type
    pushHistory(type, { keepImage: true })
  } catch (e) {
    alert('处理失败：' + e.message)
  } finally {
    loading.value = false
  }
}

async function onExport() {
  const canvas = document.querySelector('.preview-canvas')
  if (!canvas) {
    alert('没有可导出的图片')
    return
  }
  const blob = await getCurrentBlob(canvas)
  if (!blob) {
    alert('导出失败')
    return
  }

  let finalBlob = blob
  if (!activeAdvancedType.value) {
    try {
      finalBlob = await callWatermark(blob)
    } catch (e) {
      alert('加水印失败：' + e.message)
      return
    }
  }

  const a = document.createElement('a')
  a.href = URL.createObjectURL(finalBlob)
  a.download = 'xingtu-export.jpg'
  a.click()
  hasExported.value = true
}

function beforeUnloadHandler(e) {
  if (hasModified.value && !hasExported.value) {
    e.preventDefault()
    e.returnValue = ''
  }
}
onMounted(() => window.addEventListener('beforeunload', beforeUnloadHandler))
onBeforeUnmount(() => window.removeEventListener('beforeunload', beforeUnloadHandler))
</script>

<style scoped>
.app-shell { height: 100vh; display: flex; flex-direction: column; background: var(--bg-main); }
.top-bar { height: 56px; padding: 0 20px; display: flex; align-items: center; justify-content: space-between; background: var(--bg-panel); border-bottom: 1px solid var(--border-color); }
.brand { display: flex; align-items: center; gap: 8px; font-weight: 700; font-size: 18px; }
.brand-star { color: var(--star-yellow); font-size: 22px; }
.unsaved-dot { width: 8px; height: 8px; border-radius: 50%; background: #FF8A00; display: inline-block; margin-left: 6px; }
.top-actions { display: flex; gap: 10px; align-items: center; }
.btn-ghost { padding: 6px 12px; border-radius: var(--radius-sm); color: var(--text-muted); }
.btn-primary { padding: 6px 16px; border-radius: var(--radius-sm); background: var(--star-yellow); color: var(--text-main); font-weight: 600; box-shadow: var(--shadow-soft); }
.hidden-input { display: none; }
.workspace { flex: 1; display: flex; min-height: 0; }
</style>