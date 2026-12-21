<template>
  <div class="app-shell">
    <header class="top-bar">
      <div class="brand">
        <span class="brand-mark">✦</span>
        <div class="brand-copy">
          <span class="brand-name">醒图工坊</span>
          <span class="brand-en">XINGTU STUDIO</span>
        </div>
        <span v-if="hasModified && !hasExported" class="unsaved-badge">有未导出的修改</span>
      </div>

      <div class="top-actions">
        <input ref="topFileInput" type="file" accept="image/*" class="hidden-input" @change="onTopFileChange" />
        <button class="top-btn" :disabled="stageBusy" @click="onImportClick">打开图片</button>
        <span class="action-divider" />
        <button class="top-btn" :disabled="stageBusy || !canUndo" @click="undoAction">撤销</button>
        <button class="top-btn" :disabled="stageBusy || !canRedo" @click="redoAction">重做</button>
        <button class="top-btn" :disabled="stageBusy || !originalImageData" @click="onRestore">还原原图</button>
        <button class="export-btn" :disabled="stageBusy || !originalImageData" @click="exportFinalImage">
          {{ exporting ? '正在导出…' : hasExported ? '再次导出' : '导出图片' }}
        </button>
      </div>
    </header>

    <div class="workspace">
      <ToolSidebar :active-tool="activeTool" @select="onSelectTool" />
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
        :preview-image-data="activePreviewData"
        :faces="faces"
        :detection="detection"
        :busy="stageBusy"
        :busy-text="busyLabel"
        @file-select="importNewFile"
        @canvas-ready="setCanvasRef"
        @push-history="onCanvasHistory"
      />
      <PropertyPanel
        :active-tool="activeTool"
        :filters="filters"
        :curve-points="curvePoints"
        :transform="transform"
        :crop="crop"
        :text-items="textItems"
        :beauty="beauty"
        :beauty-target="beautyTarget"
        :enhance-previewing="enhancePreviewing"
        :enhance-config="enhanceConfig"
        :advanced="advanced"
        :watermark="watermark"
        :detection="detection"
        :faces="faces"
        :beauty-previewing="beautyPreviewing"
        :beauty-busy="beautyBusy"
        :watermark-preview-active="watermarkPreviewActive"
        :can-undo="canUndo"
        :beauty-records="beautyRecords"
        :loading="panelLoading"
        @reset-filters="resetFilters"
        @push-history="pushHistory"
        @apply-crop="applyCrop"
        @toggle-crop="toggleCrop"
        @update-curve-points="curvePoints = $event"
        @add-text="addTextItem('醒图工坊')"
        @remove-text="removeTextItem"
        @detect-faces="onDetectFaces"
        @preview-beauty="startBeautyPreview()"
        @cancel-beauty="cancelBeautyPreviewAction"
        @apply-beauty="applyBeauty"
        @undo-beauty="undoAction"
        @reset-beauty="resetBeautyParamsAction"
        @beauty-interaction-start="onBeautyInteractionStart"
        @beauty-param-input="onBeautyParamInput"
        @select-beauty-target="onSelectBeautyTarget"
        @copy-beauty-to-all="copyBeautyToAllAction"
        @enhance-param-input="onEnhanceParamInput"
        @toggle-enhance="toggleEnhanceEffect"
        @commit-enhance="commitEnhancePreview"
        @cancel-enhance="cancelEnhancePreviewAction"
        @generate-watermark="generateWatermarkPreview"
        @cancel-watermark="cancelWatermarkPreviewAction"
        @export-watermark="exportFinalImage"
      />
    </div>

    <Transition name="toast">
      <div v-if="notice" class="toast" :class="`toast-${noticeKind}`" role="status" aria-live="polite">
        <span class="toast-mark" />{{ notice }}
      </div>
    </Transition>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, reactive, ref, shallowRef, watch } from 'vue'
import ToolSidebar from './components/ToolSidebar.vue'
import CanvasStage from './components/CanvasStage.vue'
import PropertyPanel from './components/PropertyPanel.vue'
import {
  blobToImageData,
  imageDataToBlob,
  useEditorState,
} from './composables/useEditorState'
import {
  callBeauty,
  callEnhance,
  callWatermark,
  detectFaces,
} from './api/imageApi'
import { BEAUTY_DEFAULTS, beautyFacesCacheKey, watermarkSignature } from './utils/beautyParams'

const loading = ref(false)
const detecting = ref(false)
const beautyStarting = ref(false)
const advancedBusy = ref(false)
const watermarkBusy = ref(false)
const exporting = ref(false)
const enhancePreviewData = shallowRef(null)
const enhancePreviewing = ref(false)
const enhanceBusy = ref(false)
const enhanceStarting = ref(false)
const enhanceBaseBlob = shallowRef(null)
const enhancePreviewKey = ref('')
const enhanceSessionId = ref(0)
const enhanceConfig = reactive({ dehazeOn: false, equalizeOn: false, sharpenOn: false, smoothOn: false })
const topFileInput = ref(null)
const canvasStageRef = ref(null)
const notice = ref('')
const noticeKind = ref('info')
let noticeTimer = null

const {
  activeTool, filters, curvePoints, transform, crop, textItems, beauty, beautyTarget, beautyFaceMap, advanced, watermark,
  originalImageData, originalBitmap, hasModified, hasExported, canUndo, canRedo, beautyRecords,
  faces, detection, beautyPreviewData, beautyPreviewing, beautyBusy, beautyBaseBlob,
  beautyPreviewKey, beautySessionId, watermarkPreviewActive, watermarkPreviewData,
  watermarkPreviewBlob, watermarkPreviewSignature,
  beautyBaselineParams,
  setCanvasRef, setImage, applyCroppedData, addTextItem, removeTextItem,
  pushHistory, undo, redo, resetFilters, resetAll, resetFaceParams,
  setFaceDetection, clearFaceDetection, cancelBeautyPreview, invalidateWatermarkPreview,
  captureBeautyBaseline, syncBeautySelection, selectBeautyTarget, copyBeautyToAll,
  commitRaster,
} = useEditorState()

let previewCache = new Map()
let previewRequestId = 0
let previewTimer = null
let autoBeautyWanted = false
let pendingBeautyBaseline = null
let pendingAutoBeautyValues = null
let enhanceCache = new Map()
let enhanceRequestId = 0
let enhanceTimer = null
let enhanceLayerActive = false
let enhanceAppliedSnapshot = null
let watermarkTimer = null
let watermarkRenderRequestId = 0

const activePreviewData = computed(() => watermarkPreviewData.value || beautyPreviewData.value || enhancePreviewData.value || null)
const stageBusy = computed(() => detecting.value || beautyStarting.value || beautyBusy.value || enhanceStarting.value || enhanceBusy.value || advancedBusy.value || watermarkBusy.value || exporting.value || loading.value)
const panelLoading = computed(() => detecting.value || beautyStarting.value || beautyBusy.value || enhanceStarting.value || enhanceBusy.value || advancedBusy.value || watermarkBusy.value || exporting.value)
const busyLabel = computed(() => {
  if (detecting.value) return '正在定位人脸…'
  if (beautyStarting.value) return '正在准备美颜预览…'
  if (beautyBusy.value) return '正在计算人脸美颜…'
  if (enhanceStarting.value) return '正在准备增强预览…'
  if (enhanceBusy.value) return '正在计算增强效果…'
  if (advancedBusy.value) return '正在处理图像增强…'
  if (watermarkBusy.value) return '正在生成水印文字…'
  if (exporting.value || loading.value) return '正在导出成品…'
  return '处理中…'
})

function notify(message, kind = 'info') {
  notice.value = message
  noticeKind.value = kind
  if (noticeTimer) clearTimeout(noticeTimer)
  noticeTimer = setTimeout(() => { notice.value = '' }, 4800)
}

function clearPreviewTimer() {
  if (previewTimer) clearTimeout(previewTimer)
  previewTimer = null
}

function cancelAutoBeauty() {
  autoBeautyWanted = false
  pendingBeautyBaseline = null
  pendingAutoBeautyValues = null
  clearPreviewTimer()
}

function resetPreviewRuntime() {
  cancelAutoBeauty()
  resetEnhancePreviewState()
  cancelWatermarkRender()
  previewRequestId += 1
  previewCache.clear()
}

function onSelectTool(tool) {
  if (tool === 'upload') {
    onImportClick()
    return
  }
  activeTool.value = tool
}

function onImportClick() {
  if (stageBusy.value) return
  if (hasModified.value && !hasExported.value) {
    if (!confirm('当前有未导出的修改，确定要打开新图片并丢弃当前修改吗？')) return
  }
  topFileInput.value?.click()
}

async function importNewFile(file) {
  if (!file || stageBusy.value) return
  try {
    resetPreviewRuntime()
    await setImage(file)
    notify(`已打开 ${file.name}。到“美颜”先点“检测人脸”，或直接拖动任一美颜滑块自动检测并预览。`, 'success')
  } catch (error) {
    notify(`打开图片失败：${error.message}`, 'error')
  }
}

async function onTopFileChange(e) {
  const file = e.target.files?.[0]
  e.target.value = ''
  if (file) await importNewFile(file)
}

function undoAction() {
  if (stageBusy.value) return
  cancelAutoBeauty()
  resetEnhancePreviewState()
  cancelWatermarkRender()
  previewRequestId += 1
  if (undo()) notify('已撤销到上一步；可以点击“重做”恢复。', 'info')
}

function redoAction() {
  if (stageBusy.value) return
  cancelAutoBeauty()
  resetEnhancePreviewState()
  cancelWatermarkRender()
  previewRequestId += 1
  if (redo()) notify('已重做这一步。', 'info')
}

function onCanvasHistory(label) {
  pushHistory(label)
}

function onRestore() {
  if (stageBusy.value) return
  if (!confirm('确定要还原到刚上传时的原图，并清除全部调色、美颜和水印设置吗？')) return
  resetPreviewRuntime()
  resetAll()
  notify('已还原到上传时的原图状态。', 'info')
}

function toggleCrop() {
  if (crop.enabled) {
    crop.enabled = false
    return
  }
  const data = canvasStageRef.value?.getCommittedImageData({ includeText: false })
  if (data) {
    crop.x = 0
    crop.y = 0
    crop.w = data.width
    crop.h = data.height
  }
  crop.enabled = true
}

function applyCrop() {
  const data = canvasStageRef.value?.getCroppedImageData()
  if (!data) return
  cancelPreviewRuntime()
  applyCroppedData(data)
  pushHistory('应用裁剪 / 旋转')
  notify('已应用裁剪或旋转，可继续修图。', 'success')
}

async function captureCommittedBlob() {
  const data = canvasStageRef.value?.getCommittedImageData()
  if (!data) throw new Error('画布尚未准备好')
  return imageDataToBlob(data, 'image/png')
}

function cancelPreviewRuntime() {
  cancelAutoBeauty()
  resetEnhancePreviewState()
  previewRequestId += 1
  previewCache.clear()
  cancelBeautyPreview()
}

// ---------- 人脸检测 ----------
async function onDetectFaces() {
  if (detecting.value || !originalImageData.value) return
  if (beautyPreviewing.value || beautyBusy.value) {
    notify('请先应用或取消当前人脸美颜预览，再重新检测。', 'warning')
    return
  }
  cancelWatermarkRender()
  detecting.value = true
  try {
    const baseBlob = await captureCommittedBlob()
    const result = await detectFaces(baseBlob)
    setFaceDetection(result)
    if (result.count > 0) {
      const names = result.faces.map(face => `${Math.round(face.score * 100)}%`).join('、')
      notify(`检测到 ${result.count} 张人脸（置信度 ${names}）；照片像素没有被修改。`, 'success')
    } else {
      notify('未检测到人脸。请尝试正面、光线均匀、无遮挡的人像照片。', 'warning')
    }
  } catch (error) {
    clearFaceDetection()
    notify(`人脸检测失败：${error.message}`, 'error')
  } finally {
    detecting.value = false
  }
}

// ---------- 人脸美颜：预览 → 取消 / 应用 ----------
async function refreshBeautyPreview(force = false) {
  if (!beautyPreviewing.value || !beautyBaseBlob.value) return
  clearPreviewTimer()
  const key = beautyFacesCacheKey(beautyFaceMap.value)
  const cacheKey = `${beautySessionId.value}:${key}`
  if (!force && previewCache.has(cacheKey)) {
    previewRequestId += 1
    beautyPreviewData.value = previewCache.get(cacheKey)
    beautyPreviewKey.value = key
    beautyBusy.value = false
    return
  }

  const requestId = ++previewRequestId
  const sessionId = beautySessionId.value
  const baseBlob = beautyBaseBlob.value
  const params = { ...beauty }
  const faceParams = beautyFaceMap.value
  beautyBusy.value = true
  try {
    const result = await callBeauty(baseBlob, params, faceParams)
    if (requestId !== previewRequestId || sessionId !== beautySessionId.value || !beautyPreviewing.value) return
    if (!result.faceDetected || result.faceCount < 1) {
      cancelPreviewRuntime()
      notify('本次试调未检测到人脸，已恢复到试调前。', 'warning')
      return
    }
    const data = await blobToImageData(result.blob)
    if (requestId !== previewRequestId || sessionId !== beautySessionId.value || !beautyPreviewing.value) return
    previewCache.set(cacheKey, data)
    beautyPreviewData.value = data
    beautyPreviewKey.value = key
  } catch (error) {
    if (requestId === previewRequestId) notify(`美颜预览失败：${error.message}`, 'error')
  } finally {
    if (requestId === previewRequestId) beautyBusy.value = false
  }
}

function scheduleBeautyPreview() {
  if (!beautyPreviewing.value) return
  clearPreviewTimer()
  previewTimer = setTimeout(() => { refreshBeautyPreview(false) }, 180)
}

// 用户第一次拖动滑块时不需要先去点“预览”：未检测到人脸就先检测，
// 然后马上用当前全部参数开始预览。之后每次滑动都从同一基底重算。
function onBeautyInteractionStart() {
  // pointerdown/keydown 发生在 v-model 改动数值之前，记录真正的试调前参数。
  if (!beautyPreviewing.value && !beautyStarting.value && !autoBeautyWanted) pendingBeautyBaseline = captureBeautyBaseline()
}

function onBeautyParamInput() {
  if (!pendingBeautyBaseline && !beautyPreviewing.value) {
    // 兼容键盘或脚本直接触发 input（没有 pointerdown）：当前值尚未写回，
    // 先从映射中取拖动前的旧值作为取消基线。
    pendingBeautyBaseline = captureBeautyBaseline()
    if (beautyTarget.value === 'all') pendingBeautyBaseline.current = { ...pendingBeautyBaseline.all }
    else pendingBeautyBaseline.current = { ...(pendingBeautyBaseline.byFace[beautyTarget.value] || BEAUTY_DEFAULTS) }
  }
  syncBeautySelection()
  if (beautyPreviewing.value) {
    scheduleBeautyPreview()
    return
  }
  if (!originalImageData.value || activeTool.value !== 'advanced' || beautyStarting.value) return
  if (detection.status !== 'done' || detection.count < 1) pendingAutoBeautyValues = { ...beauty }
  autoBeautyWanted = true
  clearPreviewTimer()
  previewTimer = setTimeout(runAutoBeauty, 180)
}

async function runAutoBeauty() {
  previewTimer = null
  if (!autoBeautyWanted) return
  if (!originalImageData.value || activeTool.value !== 'advanced') {
    autoBeautyWanted = false
    return
  }
  if (exporting.value || advancedBusy.value || watermarkBusy.value) {
    autoBeautyWanted = false
    notify('当前有整图处理任务，完成后再拖动美颜滑块即可实时预览。', 'warning')
    return
  }
  if (beautyPreviewing.value) {
    autoBeautyWanted = false
    await refreshBeautyPreview(false)
    return
  }
  if (detecting.value || beautyStarting.value || beautyBusy.value) {
    previewTimer = setTimeout(runAutoBeauty, 140)
    return
  }

  // 照片有变化或从未检测过时，自动补一次检测；检测完成后继续自动预览。
  // 检测返回会初始化空白人脸参数，所以这里要恢复用户刚刚拖出的目标值。
  const desiredValues = detection.status !== 'done' || detection.count < 1 ? pendingAutoBeautyValues : null
  if (detection.status !== 'done' || detection.count < 1) await onDetectFaces()
  autoBeautyWanted = false
  clearPreviewTimer()
  if (detection.status === 'done' && detection.count > 0 && !stageBusy.value && !beautyPreviewing.value) {
    if (desiredValues) {
      Object.assign(beauty, desiredValues)
      syncBeautySelection()
    }
    pendingAutoBeautyValues = null
    await startBeautyPreview({ baseline: pendingBeautyBaseline || captureBeautyBaseline() })
  }
}

async function startBeautyPreview(options = {}) {
  if (stageBusy.value || beautyPreviewing.value || beautyStarting.value) return
  if (detection.status !== 'done' || detection.count < 1) {
    notify('请先点击“检测人脸”，确认照片中有人脸后再预览美颜。', 'warning')
    return
  }
  const baseline = options.baseline || pendingBeautyBaseline || captureBeautyBaseline()
  cancelAutoBeauty()
  cancelWatermarkRender()
  beautyStarting.value = true
  try {
    const baseBlob = await captureCommittedBlob()
    cancelBeautyPreview()
    previewRequestId += 1
    previewCache.clear()
    beautyBaseBlob.value = baseBlob
    beautyBaselineParams.value = baseline
    beautyPreviewing.value = true
    await refreshBeautyPreview(true)
  } catch (error) {
    cancelBeautyPreview()
    notify(`无法开始美颜预览：${error.message}`, 'error')
  } finally {
    beautyStarting.value = false
  }
}

function cancelBeautyPreviewAction() {
  cancelAutoBeauty()
  previewRequestId += 1
  cancelBeautyPreview()
  notify('已取消预览，照片和参数均恢复到试调前。', 'info')
}

async function applyBeauty() {
  if (!beautyPreviewing.value || beautyBusy.value) return
  cancelAutoBeauty()
  const key = beautyFacesCacheKey(beautyFaceMap.value)
  if (beautyPreviewKey.value !== key || !beautyPreviewData.value) {
    await refreshBeautyPreview(false)
    if (beautyPreviewKey.value !== key || beautyBusy.value || !beautyPreviewing.value) return
  }
  const data = beautyPreviewData.value
  const faceParams = JSON.parse(JSON.stringify(beautyFaceMap.value))
  if (!data) return
  commitRaster(data, {
    label: '应用人脸美颜',
    kind: 'beauty',
    details: faceParams,
    keepFaces: detection.status === 'done',
  })
  notify('已应用人脸美颜并新增一条美颜记录；可用“撤销”回到应用前。', 'success')
}

function resetBeautyParamsAction() {
  resetFaceParams()
  if (beautyPreviewing.value) scheduleBeautyPreview()
  notify(beautyPreviewing.value ? '所有人脸的参数已归零，正在按当前基底重新预览。' : '所有人脸的参数已归零，可直接拖动任一滑块开始预览。', 'info')
}

function onSelectBeautyTarget(target) {
  selectBeautyTarget(target)
}

function copyBeautyToAllAction() {
  pendingBeautyBaseline = null
  copyBeautyToAll()
  if (beautyPreviewing.value) scheduleBeautyPreview()
  notify('已把当前人脸的美颜参数复制到全部人脸；仍可继续单独调整每个人。', 'success')
}

// ---------- 图像增强：从同一干净基底组合多层效果，重复预览/应用不会叠加 ----------
const ENHANCE_NAMES = { dehaze: '去雾', equalize: '直方图均衡化', sharpen: '锐化', smooth: '平滑' }

function enhanceConfigSnapshot() {
  return {
    dehazeOn: enhanceConfig.dehazeOn,
    equalizeOn: enhanceConfig.equalizeOn,
    sharpenOn: enhanceConfig.sharpenOn,
    smoothOn: enhanceConfig.smoothOn,
    dehazeStrength: advanced.dehazeStrength,
    sharpenAmount: advanced.sharpenAmount,
    smoothLevel: advanced.smoothLevel,
  }
}

function applyEnhanceSnapshot(snapshot) {
  if (!snapshot) return
  enhanceConfig.dehazeOn = snapshot.dehazeOn
  enhanceConfig.equalizeOn = snapshot.equalizeOn
  enhanceConfig.sharpenOn = snapshot.sharpenOn
  enhanceConfig.smoothOn = snapshot.smoothOn
  advanced.dehazeStrength = snapshot.dehazeStrength
  advanced.sharpenAmount = snapshot.sharpenAmount
  advanced.smoothLevel = snapshot.smoothLevel
}

function enhanceActiveNames(snapshot = enhanceConfigSnapshot()) {
  const names = []
  if (snapshot.dehazeOn) names.push(ENHANCE_NAMES.dehaze)
  if (snapshot.equalizeOn) names.push(ENHANCE_NAMES.equalize)
  if (snapshot.smoothOn) names.push(ENHANCE_NAMES.smooth)
  if (snapshot.sharpenOn) names.push(ENHANCE_NAMES.sharpen)
  return names
}

function enhanceStackKey(snapshot = enhanceConfigSnapshot()) {
  return JSON.stringify([
    snapshot.dehazeOn ? Number(snapshot.dehazeStrength) : 0,
    snapshot.equalizeOn ? 1 : 0,
    snapshot.smoothOn ? Number(snapshot.smoothLevel) : 0,
    snapshot.sharpenOn ? Number(Number(snapshot.sharpenAmount).toFixed(1)) : 0,
  ])
}

function stopEnhanceTransient() {
  if (enhanceTimer) clearTimeout(enhanceTimer)
  enhanceTimer = null
  enhanceRequestId += 1
  enhancePreviewData.value = null
  enhancePreviewing.value = false
  enhanceBusy.value = false
  enhanceStarting.value = false
  enhancePreviewKey.value = ''
}

// 完全结束增强层（换图、裁剪、撤销/重做、离开工具时调用）。
function resetEnhancePreviewState() {
  stopEnhanceTransient()
  enhanceSessionId.value += 1
  enhanceCache.clear()
  enhanceBaseBlob.value = null
  enhanceLayerActive = false
  enhanceAppliedSnapshot = null
  enhanceConfig.dehazeOn = false
  enhanceConfig.equalizeOn = false
  enhanceConfig.sharpenOn = false
  enhanceConfig.smoothOn = false
}

function discardEnhancePreview() {
  stopEnhanceTransient()
  if (enhanceAppliedSnapshot) {
    applyEnhanceSnapshot(enhanceAppliedSnapshot)
    enhanceLayerActive = true
  } else {
    enhanceCache.clear()
    enhanceLayerActive = false
    enhanceBaseBlob.value = null
    enhanceSessionId.value += 1
    enhanceConfig.dehazeOn = false
    enhanceConfig.equalizeOn = false
    enhanceConfig.sharpenOn = false
    enhanceConfig.smoothOn = false
  }
}

function scheduleEnhancePreview(delay = 160) {
  if (!originalImageData.value || activeTool.value !== 'enhance') return
  if (enhanceTimer) clearTimeout(enhanceTimer)
  enhanceTimer = setTimeout(runEnhanceInput, delay)
}

function onEnhanceParamInput(type) {
  if (!originalImageData.value || activeTool.value !== 'enhance') return
  enhanceConfig[`${type}On`] = true
  scheduleEnhancePreview()
}

function toggleEnhanceEffect(type) {
  if (!originalImageData.value || activeTool.value !== 'enhance') return
  if (enhanceStarting.value || advancedBusy.value || watermarkBusy.value || exporting.value) return
  enhanceConfig[`${type}On`] = !enhanceConfig[`${type}On`]
  scheduleEnhancePreview(30)
}

async function runEnhanceInput() {
  enhanceTimer = null
  if (activeTool.value !== 'enhance' || !originalImageData.value) return
  if (enhanceStarting.value || enhanceBusy.value) {
    enhanceTimer = setTimeout(runEnhanceInput, 90)
    return
  }
  if (advancedBusy.value || watermarkBusy.value || exporting.value || detecting.value
    || beautyPreviewing.value || beautyBusy.value || beautyStarting.value) {
    enhanceTimer = setTimeout(runEnhanceInput, 120)
    return
  }
  if (!enhanceLayerActive) await startEnhanceLayer()
  else await refreshEnhancePreview(false)
}

async function startEnhanceLayer() {
  if (enhanceStarting.value) return
  if (advancedBusy.value || watermarkBusy.value || exporting.value) return
  if (beautyPreviewing.value || beautyBusy.value || beautyStarting.value) {
    notify('请先应用或取消人脸美颜预览。', 'warning')
    return
  }
  enhanceStarting.value = true
  try {
    // 这个干净基底在本轮增强中保持不变；之后所有滑块都从它重新组合，绝不从处理后的图再处理。
    const originBlob = await captureCommittedBlob()
    if (activeTool.value !== 'enhance') return
    enhanceRequestId += 1
    enhanceSessionId.value += 1
    enhanceCache.clear()
    enhanceBaseBlob.value = originBlob
    enhanceLayerActive = true
    enhanceAppliedSnapshot = null
    enhancePreviewing.value = true
    await refreshEnhancePreview(true)
  } catch (error) {
    resetEnhancePreviewState()
    notify(`无法开始增强预览：${error.message}`, 'error')
  } finally {
    enhanceStarting.value = false
  }
}

async function refreshEnhancePreview(force = false) {
  if (!enhanceLayerActive || !enhanceBaseBlob.value) return
  if (enhanceTimer) clearTimeout(enhanceTimer)
  enhanceTimer = null
  const snapshot = enhanceConfigSnapshot()
  const key = enhanceStackKey(snapshot)
  const cacheKey = `${enhanceSessionId.value}:${key}`
  if (!force && enhanceCache.has(cacheKey)) {
    enhanceRequestId += 1
    enhancePreviewData.value = enhanceCache.get(cacheKey)
    enhancePreviewKey.value = key
    enhancePreviewing.value = true
    enhanceBusy.value = false
    return
  }
  const requestId = ++enhanceRequestId
  const sessionId = enhanceSessionId.value
  const baseBlob = enhanceBaseBlob.value
  enhancePreviewing.value = true
  enhanceBusy.value = true
  try {
    if (enhanceActiveNames(snapshot).length === 0) {
      // 所有效果都移除时直接显示干净基底，不经有损编码，保证逐像素回到原图。
      const originalData = await blobToImageData(baseBlob)
      if (requestId !== enhanceRequestId || sessionId !== enhanceSessionId.value || !enhancePreviewing.value) return
      enhanceCache.set(cacheKey, originalData)
      enhancePreviewData.value = originalData
      enhancePreviewKey.value = key
      return
    }
    const outBlob = await callEnhance(baseBlob, snapshot)
    if (requestId !== enhanceRequestId || sessionId !== enhanceSessionId.value || !enhancePreviewing.value) return
    const data = await blobToImageData(outBlob)
    if (requestId !== enhanceRequestId || sessionId !== enhanceSessionId.value || !enhancePreviewing.value) return
    enhanceCache.set(cacheKey, data)
    enhancePreviewData.value = data
    enhancePreviewKey.value = key
  } catch (error) {
    if (requestId === enhanceRequestId) {
      discardEnhancePreview()
      notify(`增强预览失败：${error.message}`, 'error')
    }
  } finally {
    if (requestId === enhanceRequestId) enhanceBusy.value = false
  }
}

async function commitEnhancePreview() {
  if (!enhancePreviewing.value || enhanceStarting.value) return
  if (enhanceBusy.value) {
    notify('预览仍在计算，请稍候。', 'info')
    return
  }
  if (enhanceTimer) clearTimeout(enhanceTimer)
  enhanceTimer = null
  const snapshot = enhanceConfigSnapshot()
  const currentKey = enhanceStackKey(snapshot)
  if (enhancePreviewKey.value !== currentKey || !enhancePreviewData.value) {
    await refreshEnhancePreview(false)
    if (enhancePreviewKey.value !== currentKey || enhanceBusy.value || !enhancePreviewing.value) return
  }
  const data = enhancePreviewData.value
  if (!data) return
  const names = enhanceActiveNames(snapshot)
  // 只清除预览层，不清空已应用的参数：相同参数再次应用不会重新叠加，而是幂等结果。
  stopEnhanceTransient()
  enhanceAppliedSnapshot = { ...snapshot }
  if (names.length === 0) {
    enhanceLayerActive = false
    enhanceBaseBlob.value = null
    enhanceAppliedSnapshot = null
    enhanceSessionId.value += 1
    enhanceCache.clear()
    enhanceConfig.dehazeOn = false
    enhanceConfig.equalizeOn = false
    enhanceConfig.sharpenOn = false
    enhanceConfig.smoothOn = false
    commitRaster(data, { label: '清除图像增强', kind: 'advanced' })
    notify('已清除全部增强效果。', 'info')
    return
  }
  commitRaster(data, { label: `图像增强 · ${names.join(' + ')}`, kind: 'advanced' })
  notify(`已应用：${names.join('、')}。可继续调整数值或添加其他增强。`, 'success')
}

function cancelEnhancePreviewAction() {
  discardEnhancePreview()
  notify('已取消增强预览。', 'info')
}

// ---------- 纯文字水印：服务端预览与单独导出 ----------
function cancelWatermarkRender() {
  if (watermarkTimer) clearTimeout(watermarkTimer)
  watermarkTimer = null
  watermarkRenderRequestId += 1
  watermarkBusy.value = false
  invalidateWatermarkPreview()
}

function scheduleWatermarkLiveRefresh(delay = 140) {
  if (!watermarkPreviewActive.value || activeTool.value !== 'watermark') return
  if (watermarkTimer) clearTimeout(watermarkTimer)
  watermarkTimer = setTimeout(() => renderWatermarkPreview({ live: true }), delay)
}

async function renderWatermarkPreview({ live = false } = {}) {
  if (!originalImageData.value) return
  if (live) {
    if (!watermarkPreviewActive.value || activeTool.value !== 'watermark') return
  } else if (stageBusy.value) {
    return
  }
  if (!watermark.brandText.trim()) {
    if (!live) notify('水印内容不能为空。', 'warning')
    return
  }
  if (live && watermarkBusy.value) {
    // 上一次预览还在计算时，等它结束后按最新数值刷新；期间旧水印继续留在画面上。
    if (watermarkTimer) clearTimeout(watermarkTimer)
    watermarkTimer = setTimeout(() => renderWatermarkPreview({ live: true }), 90)
    return
  }
  if (!live && watermarkTimer) clearTimeout(watermarkTimer)
  watermarkTimer = null
  const requestId = ++watermarkRenderRequestId
  watermarkBusy.value = true
  try {
    const baseBlob = await captureCommittedBlob()
    const snapshot = { ...watermark }
    const signature = watermarkSignature(snapshot)
    const outputBlob = await callWatermark(baseBlob, snapshot)
    if (requestId !== watermarkRenderRequestId || activeTool.value !== 'watermark') return
    if (live && !watermarkPreviewActive.value) return
    const imageData = await blobToImageData(outputBlob)
    if (requestId !== watermarkRenderRequestId || activeTool.value !== 'watermark') return
    if (live && !watermarkPreviewActive.value) return
    watermarkPreviewData.value = imageData
    watermarkPreviewBlob.value = outputBlob
    watermarkPreviewSignature.value = signature
    watermarkPreviewActive.value = true
    if (!live) notify('水印预览已生成，可继续调整透明度。', 'success')
  } catch (error) {
    if (requestId === watermarkRenderRequestId) {
      cancelWatermarkRender()
      notify(`生成水印失败：${error.message}`, 'error')
    }
  } finally {
    if (requestId === watermarkRenderRequestId) watermarkBusy.value = false
  }
}

async function generateWatermarkPreview() {
  await renderWatermarkPreview({ live: false })
}

function cancelWatermarkPreviewAction() {
  cancelWatermarkRender()
  notify('已关闭水印预览，返回未加水印的当前照片。', 'info')
}

function downloadBlob(blob) {
  const now = new Date()
  const pad = value => String(value).padStart(2, '0')
  const stamp = `${now.getFullYear()}${pad(now.getMonth() + 1)}${pad(now.getDate())}-${pad(now.getHours())}${pad(now.getMinutes())}${pad(now.getSeconds())}`
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = `xingtu-export-${stamp}.png`
  a.style.display = 'none'
  document.body.appendChild(a)
  a.click()
  a.remove()
  setTimeout(() => URL.revokeObjectURL(url), 30000)
}

async function exportFinalImage() {
  if (stageBusy.value || !originalImageData.value) return
  if (beautyPreviewing.value || beautyBusy.value) {
    notify('请先点击“应用人脸美颜”或“取消预览”，再导出成品。', 'warning')
    return
  }
  if (enhancePreviewing.value || enhanceBusy.value || enhanceStarting.value) {
    notify('请先点击“应用当前增强”或“取消预览”，再导出成品。', 'warning')
    return
  }
  if (!watermark.brandText.trim()) {
    notify('水印内容不能为空，请到“水印”面板填写后再导出。', 'warning')
    return
  }
  exporting.value = true
  try {
    let outputBlob
    const signature = watermarkSignature(watermark)
    if (watermarkPreviewActive.value && watermarkPreviewSignature.value === signature && watermarkPreviewBlob.value) {
      outputBlob = watermarkPreviewBlob.value
    } else {
      const baseBlob = await captureCommittedBlob()
      outputBlob = await callWatermark(baseBlob, { ...watermark })
    }
    downloadBlob(outputBlob)
    hasExported.value = true
    notify('已导出纯文字水印的 PNG 成品（只有文字字形，人脸框不在图片中）。', 'success')
  } catch (error) {
    notify(`导出失败：${error.message}`, 'error')
  } finally {
    exporting.value = false
  }
}

watch(activeTool, () => {
  cancelAutoBeauty()
  resetEnhancePreviewState()
  previewRequestId += 1
  if (beautyPreviewing.value || beautyBusy.value) cancelBeautyPreview()
  if (watermarkPreviewActive.value || watermarkBusy.value || watermarkTimer) cancelWatermarkRender()
})

watch(
  () => [transform.rotate, crop.enabled, crop.x, crop.y, crop.w, crop.h],
  () => {
    cancelAutoBeauty()
    resetEnhancePreviewState()
    if (faces.value.length || detection.status === 'done') clearFaceDetection()
    if (beautyPreviewing.value || beautyBusy.value) cancelBeautyPreview()
  },
)

watch(
  () => [
    originalImageData.value,
    filters.brightness, filters.contrast, filters.saturation, filters.exposure,
    filters.temperature, filters.tint, filters.lightness, filters.hue, filters.hslSat, filters.hslLight,
    curvePoints.value, transform.rotate, crop.enabled, crop.x, crop.y, crop.w, crop.h,
    textItems.value,
  ],
  () => {
    if (watermarkPreviewActive.value || watermarkBusy.value || watermarkTimer) cancelWatermarkRender()
  },
  { deep: true },
)

watch(
  () => [
    watermark.brandText, watermark.opacity, watermark.showDate, watermark.date,
    watermark.showCapture, watermark.capturedAt, watermark.location,
  ],
  () => {
    if (watermarkPreviewActive.value || watermarkBusy.value) scheduleWatermarkLiveRefresh()
  },
)

function beforeUnloadHandler(e) {
  if (hasModified.value && !hasExported.value) {
    e.preventDefault()
    e.returnValue = ''
  }
}
onMounted(() => window.addEventListener('beforeunload', beforeUnloadHandler))
onBeforeUnmount(() => {
  window.removeEventListener('beforeunload', beforeUnloadHandler)
  clearPreviewTimer()
  resetEnhancePreviewState()
  cancelWatermarkRender()
  if (noticeTimer) clearTimeout(noticeTimer)
})
</script>

<style scoped>
.app-shell { height: 100vh; display: flex; flex-direction: column; background: var(--bg-main); color: var(--text-main); overflow: hidden; }
.top-bar { height: 64px; padding: 0 24px; display: flex; align-items: center; justify-content: space-between; gap: 20px; background: rgba(255,253,247,.96); border-bottom: 1px solid var(--border-color); box-shadow: 0 2px 12px rgba(83,57,12,.035); position: relative; z-index: 20; }
.brand { display: flex; align-items: center; gap: 10px; min-width: 0; }
.brand-mark { display: grid; place-items: center; width: 36px; height: 36px; border-radius: 11px; background: linear-gradient(145deg, #ffd867, #f1b92d); color: #4b3508; font-size: 21px; box-shadow: 0 5px 14px rgba(220,155,20,.25); }
.brand-copy { display: flex; flex-direction: column; line-height: 1.05; gap: 4px; }
.brand-name { font-size: 19px; font-weight: 800; letter-spacing: .04em; color: #3d301b; white-space: nowrap; }
.brand-en { font-size: 8px; letter-spacing: .23em; color: #9c845a; font-weight: 700; }
.unsaved-badge { margin-left: 8px; padding: 4px 8px; border-radius: 99px; color: #8a5b07; background: #fff2cb; font-size: 10px; font-weight: 600; white-space: nowrap; }
.top-actions { display: flex; align-items: center; gap: 4px; flex-wrap: nowrap; }
.top-btn { padding: 8px 11px; border-radius: var(--radius-sm); color: #746446; font-size: 13px; font-weight: 500; white-space: nowrap; transition: background .16s, color .16s; }
.top-btn:hover:not(:disabled) { background: #f8efd8; color: #3d301b; }
.top-btn:disabled { opacity: .36; cursor: not-allowed; }
.action-divider { width: 1px; height: 20px; background: var(--border-color); margin: 0 7px; }
.export-btn { margin-left: 8px; padding: 10px 20px; border-radius: 10px; background: linear-gradient(135deg, #ffd15c, #f5b82e); color: #382806; font-size: 13px; font-weight: 800; letter-spacing: .02em; box-shadow: 0 6px 16px rgba(222,156,18,.25); transition: transform .16s, box-shadow .16s; white-space: nowrap; }
.export-btn:hover:not(:disabled) { transform: translateY(-1px); box-shadow: 0 9px 18px rgba(222,156,18,.32); }
.export-btn:disabled { opacity: .48; cursor: not-allowed; }
.hidden-input { display: none; }
.workspace { flex: 1; display: flex; min-height: 0; }
.toast { position: fixed; left: 50%; bottom: 26px; transform: translateX(-50%); z-index: 100; max-width: min(740px, calc(100vw - 36px)); display: flex; align-items: center; gap: 9px; padding: 12px 18px; border: 1px solid rgba(237,204,130,.5); border-radius: 12px; background: rgba(56,43,19,.95); color: #fff5d9; font-size: 13px; line-height: 1.55; box-shadow: 0 12px 36px rgba(48,31,0,.22); backdrop-filter: blur(10px); }
.toast-mark { flex: 0 0 auto; width: 7px; height: 7px; border-radius: 50%; background: #ffd15c; box-shadow: 0 0 0 4px rgba(255,209,92,.12); }
.toast-success .toast-mark { background: #8ee0a5; }
.toast-warning .toast-mark, .toast-error .toast-mark { background: #ff9d6e; }
.toast-enter-active, .toast-leave-active { transition: opacity .2s ease, transform .2s ease; }
.toast-enter-from, .toast-leave-to { opacity: 0; transform: translate(-50%, 8px); }
@media (max-width: 1120px) {
  .top-bar { padding: 0 16px; }
  .unsaved-badge { display: none; }
  .top-btn { padding: 8px 8px; }
  .export-btn { padding: 9px 15px; }
}
</style>
