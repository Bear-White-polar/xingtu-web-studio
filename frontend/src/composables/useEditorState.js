import { computed, reactive, ref, shallowRef } from 'vue'
import {
  BEAUTY_DEFAULTS,
  createWatermarkDefaults,
  summarizeBeautyByFace,
} from '../utils/beautyParams'

export function cloneImageData(imageData) {
  if (!imageData) return null
  return new ImageData(new Uint8ClampedArray(imageData.data), imageData.width, imageData.height)
}

export function imageDataToCanvas(imageData) {
  const canvas = document.createElement('canvas')
  canvas.width = imageData.width
  canvas.height = imageData.height
  canvas.getContext('2d').putImageData(imageData, 0, 0)
  return canvas
}

export async function blobToImageData(blob) {
  const bitmap = await createImageBitmap(blob)
  try {
    const canvas = document.createElement('canvas')
    canvas.width = bitmap.width
    canvas.height = bitmap.height
    const ctx = canvas.getContext('2d', { willReadFrequently: true })
    ctx.drawImage(bitmap, 0, 0)
    return ctx.getImageData(0, 0, canvas.width, canvas.height)
  } finally {
    bitmap.close()
  }
}

export function imageDataToBlob(imageData, type = 'image/png') {
  return new Promise((resolve, reject) => {
    imageDataToCanvas(imageData).toBlob(blob => {
      if (blob) resolve(blob)
      else reject(new Error('无法把画布编码成图片'))
    }, type)
  })
}

const ZERO_FILTERS = {
  brightness: 0, contrast: 0, saturation: 0, exposure: 0, temperature: 0, tint: 0,
  lightness: 0, hue: 0, hslSat: 0, hslLight: 0,
}
const DEFAULT_ADVANCED = { dehazeStrength: 55, sharpenAmount: 1.0, smoothLevel: 2 }

function clone(value) {
  return JSON.parse(JSON.stringify(value))
}

export function useEditorState() {
  const imageSrc = ref('')
  const activeTool = ref('upload')
  const history = shallowRef([])
  const historyIndex = ref(-1)

  const originalFile = shallowRef(null)
  const originalBitmap = shallowRef(null)
  const originalImageData = shallowRef(null)
  const pristineImageData = shallowRef(null)
  const previewCanvas = shallowRef(null)

  const hasModified = ref(false)
  const hasExported = ref(false)

  const filters = reactive({ ...ZERO_FILTERS })
  const curvePoints = shallowRef([{ x: 0, y: 0 }, { x: 1, y: 1 }])
  const transform = reactive({ rotate: 0 })
  const crop = reactive({ enabled: false, x: 0, y: 0, w: 0, h: 0 })
  const textItems = ref([])
  let textId = 1

  // 所有美颜数值都是整数：0 表示关闭该项，正负号含义见 beautyParams.js。
  const beauty = reactive({ ...BEAUTY_DEFAULTS })
  const beautyAll = reactive({ ...BEAUTY_DEFAULTS })
  const beautyByFace = reactive({})
  const beautyTarget = ref('all')
  const advanced = reactive({ ...DEFAULT_ADVANCED })
  const watermark = reactive(createWatermarkDefaults())

  // 人脸框是独立的预览层，不属于像素基底，也不会进入历史或导出。
  const faces = shallowRef([])
  const detection = reactive({ status: 'idle', error: '', width: 0, height: 0, count: 0, elapsedMs: 0 })

  // 人脸预览：beautyPreviewData 只存在于当前试调会话，取消时直接丢弃。
  const beautyPreviewData = shallowRef(null)
  const beautyPreviewing = ref(false)
  const beautyBusy = ref(false)
  const beautyBaseBlob = shallowRef(null)
  const beautyPreviewKey = ref('')
  const beautySessionId = ref(0)
  const beautyBaselineParams = shallowRef(null)

  // 水印预览：保存服务端返回的完整成品；设置或底图变化时立即失效。
  const watermarkPreviewActive = ref(false)
  const watermarkPreviewData = shallowRef(null)
  const watermarkPreviewBlob = shallowRef(null)
  const watermarkPreviewSignature = ref('')

  const canUndo = computed(() => historyIndex.value > 0)
  const canRedo = computed(() => historyIndex.value >= 0 && historyIndex.value < history.value.length - 1)
  const beautyRecords = computed(() => {
    const records = []
    for (let i = 1; i <= historyIndex.value; i++) {
      const entry = history.value[i]
      if (entry?.kind === 'beauty') {
        records.push({
          id: entry.id,
          index: records.length + 1,
          label: entry.label,
          summary: summarizeBeautyByFace(entry.details || {}),
        })
      }
    }
    return records
  })

  function setCanvasRef(canvas) {
    previewCanvas.value = canvas
  }

  function setBaseImageData(imageData) {
    originalImageData.value = imageData
    originalBitmap.value = imageData ? imageDataToCanvas(imageData) : null
  }

  function clearFaceDetection() {
    faces.value = []
    detection.status = 'idle'
    detection.error = ''
    detection.width = 0
    detection.height = 0
    detection.count = 0
    detection.elapsedMs = 0
    resetFaceParams([])
  }

  function setFaceDetection(result) {
    faces.value = Array.isArray(result.faces) ? result.faces : []
    detection.status = 'done'
    detection.error = ''
    detection.width = Number(result.image?.width || 0)
    detection.height = Number(result.image?.height || 0)
    detection.count = Number(result.count ?? faces.value.length)
    detection.elapsedMs = Number(result.elapsed_ms || 0)
    resetFaceParams(faces.value)
  }

  function cancelBeautyPreview() {
    beautyPreviewing.value = false
    beautyPreviewData.value = null
    beautyBusy.value = false
    beautyBaseBlob.value = null
    beautyPreviewKey.value = ''
    // “取消预览”同时丢弃本次试调的滑块值，恢复到进入预览前的参数。
    if (beautyBaselineParams.value) restoreBeautyState(beautyBaselineParams.value)
    beautyBaselineParams.value = null
    beautySessionId.value += 1
  }

  function invalidateWatermarkPreview() {
    watermarkPreviewActive.value = false
    watermarkPreviewData.value = null
    watermarkPreviewBlob.value = null
    watermarkPreviewSignature.value = ''
  }

  const beautyFaceMap = computed(() => {
    const result = {}
    for (const face of faces.value) {
      const id = Number(face.id)
      if (Number.isInteger(id) && id > 0) result[id] = { ...(beautyByFace[id] || BEAUTY_DEFAULTS) }
    }
    return result
  })

  function captureBeautyBaseline() {
    return {
      target: beautyTarget.value,
      current: { ...beauty },
      all: { ...beautyAll },
      byFace: clone(beautyByFace),
    }
  }

  function restoreBeautyState(snapshot) {
    if (!snapshot) return
    for (const key of Object.keys(beautyByFace)) delete beautyByFace[key]
    Object.assign(beautyByFace, clone(snapshot.byFace || {}))
    for (const face of faces.value) {
      const id = Number(face.id)
      if (Number.isInteger(id) && id > 0 && !beautyByFace[id]) beautyByFace[id] = { ...BEAUTY_DEFAULTS }
    }
    Object.assign(beautyAll, snapshot.all || BEAUTY_DEFAULTS)
    beautyTarget.value = snapshot.target ?? 'all'
    Object.assign(beauty, snapshot.current || snapshot.all || BEAUTY_DEFAULTS)
  }

  // 滑块当前值写回选中的目标；选择“全部人脸”时同步写入每一张脸。
  function syncBeautySelection() {
    const current = { ...beauty }
    if (beautyTarget.value === 'all') {
      Object.assign(beautyAll, current)
      for (const face of faces.value) {
        const id = Number(face.id)
        if (!beautyByFace[id]) beautyByFace[id] = { ...BEAUTY_DEFAULTS }
        Object.assign(beautyByFace[id], current)
      }
      return
    }
    const id = Number(beautyTarget.value)
    if (!Number.isInteger(id) || id < 1) return
    if (!beautyByFace[id]) beautyByFace[id] = { ...BEAUTY_DEFAULTS }
    Object.assign(beautyByFace[id], current)
  }

  function selectBeautyTarget(target) {
    const next = target === 'all' ? 'all' : Number(target)
    if (next === beautyTarget.value) return
    syncBeautySelection()
    beautyTarget.value = next
    if (next === 'all') Object.assign(beauty, beautyAll)
    else Object.assign(beauty, beautyByFace[next] || BEAUTY_DEFAULTS)
  }

  function copyBeautyToAll() {
    syncBeautySelection()
    const current = { ...beauty }
    Object.assign(beautyAll, current)
    for (const face of faces.value) {
      const id = Number(face.id)
      if (!beautyByFace[id]) beautyByFace[id] = { ...BEAUTY_DEFAULTS }
      Object.assign(beautyByFace[id], current)
    }
  }

  function resetFaceParams(faceList = faces.value) {
    for (const key of Object.keys(beautyByFace)) delete beautyByFace[key]
    for (const face of faceList) {
      const id = Number(face.id)
      if (Number.isInteger(id) && id > 0) beautyByFace[id] = { ...BEAUTY_DEFAULTS }
    }
    Object.assign(beautyAll, BEAUTY_DEFAULTS)
    Object.assign(beauty, BEAUTY_DEFAULTS)
    beautyTarget.value = 'all'
  }

  function resetFiltersAndGeometry(width, height) {
    Object.assign(filters, ZERO_FILTERS)
    curvePoints.value = [{ x: 0, y: 0 }, { x: 1, y: 1 }]
    transform.rotate = 0
    Object.assign(crop, { enabled: false, x: 0, y: 0, w: width, h: height })
  }

  function clearAllPreviewState() {
    cancelBeautyPreview()
    invalidateWatermarkPreview()
    clearFaceDetection()
  }

  async function setImage(file) {
    if (!file) return
    const url = URL.createObjectURL(file)
    const img = await loadImage(url)
    if (imageSrc.value) URL.revokeObjectURL(imageSrc.value)
    imageSrc.value = url
    originalFile.value = file
    await loadImageToState(img)
    activeTool.value = 'adjust'
    clearAllPreviewState()
    resetFaceParams()
    Object.assign(advanced, DEFAULT_ADVANCED)
    Object.assign(watermark, createWatermarkDefaults())
    textItems.value = []
    resetFiltersAndGeometry(originalImageData.value.width, originalImageData.value.height)
    history.value = []
    historyIndex.value = -1
    hasExported.value = false
    pushHistory('导入原图', 'upload', null, { clean: true })
  }

  async function loadImageToState(img) {
    const maxSide = 1200
    const scale = Math.min(1, maxSide / Math.max(img.width, img.height))
    const w = Math.round(img.width * scale)
    const h = Math.round(img.height * scale)
    const off = document.createElement('canvas')
    off.width = w
    off.height = h
    const ctx = off.getContext('2d', { willReadFrequently: true })
    ctx.drawImage(img, 0, 0, w, h)
    const data = ctx.getImageData(0, 0, w, h)
    pristineImageData.value = data
    setBaseImageData(data)
    Object.assign(crop, { enabled: false, x: 0, y: 0, w, h })
    transform.rotate = 0
  }

  function addTextItem(content = '星图') {
    textItems.value.push({
      id: textId++,
      content,
      x: 0.5,
      y: 0.5,
      fontSize: 32,
      color: '#4A3F2A',
      visible: true,
    })
    markModified()
  }

  function removeTextItem(id) {
    textItems.value = textItems.value.filter(t => t.id !== id)
    markModified()
  }

  function markModified(value = true) {
    hasModified.value = value
    if (value) hasExported.value = false
  }

  // baseImageData 不可变：历史快照保存引用，只有真正烘焙像素时才创建新 ImageData。
  function pushHistory(label, kind = 'edit', details = null, options = {}) {
    const snapshot = {
      id: `${Date.now()}-${history.value.length}-${Math.random().toString(36).slice(2, 7)}`,
      label,
      kind,
      details: details ? clone(details) : null,
      filters: { ...filters },
      curvePoints: clone(curvePoints.value),
      transform: { ...transform },
      crop: { ...crop },
      textItems: clone(textItems.value),
      watermark: clone({ ...watermark }),
      baseImageData: originalImageData.value,
    }
    history.value = [...history.value.slice(0, historyIndex.value + 1), snapshot]
    historyIndex.value = history.value.length - 1
    markModified(options.clean ? false : true)
  }

  function applyHistory(snapshot) {
    cancelBeautyPreview()
    invalidateWatermarkPreview()
    Object.assign(filters, snapshot.filters)
    curvePoints.value = clone(snapshot.curvePoints)
    Object.assign(transform, snapshot.transform)
    Object.assign(crop, snapshot.crop)
    textItems.value = clone(snapshot.textItems)
    Object.assign(watermark, snapshot.watermark)
    resetFaceParams()
    setBaseImageData(snapshot.baseImageData)
    clearFaceDetection()
    hasExported.value = false
    hasModified.value = historyIndex.value > 0
  }

  function undo() {
    if (!canUndo.value) return false
    historyIndex.value -= 1
    applyHistory(history.value[historyIndex.value])
    return true
  }

  function redo() {
    if (!canRedo.value) return false
    historyIndex.value += 1
    applyHistory(history.value[historyIndex.value])
    return true
  }

  function resetFilters() {
    Object.assign(filters, ZERO_FILTERS)
    curvePoints.value = [{ x: 0, y: 0 }, { x: 1, y: 1 }]
    transform.rotate = 0
    pushHistory('重置调色')
  }

  function resetAll() {
    if (!pristineImageData.value) return
    cancelBeautyPreview()
    invalidateWatermarkPreview()
    resetFaceParams()
    Object.assign(advanced, DEFAULT_ADVANCED)
    Object.assign(watermark, createWatermarkDefaults())
    textItems.value = []
    resetFiltersAndGeometry(pristineImageData.value.width, pristineImageData.value.height)
    setBaseImageData(pristineImageData.value)
    clearFaceDetection()
    pushHistory('还原原图', 'restore', null, { clean: true })
  }

  // 将画布上已确认的像素结果烘焙为新基底，并清除已被烘焙的即时调色参数。
  function commitRaster(imageData, { label, kind = 'advanced', details = null, keepFaces = false } = {}) {
    if (!imageData) return
    const faceBackup = keepFaces ? faces.value : []
    const detectionBackup = keepFaces ? { ...detection } : null
    cancelBeautyPreview()
    invalidateWatermarkPreview()
    resetFaceParams()
    filters.brightness = 0
    Object.assign(filters, ZERO_FILTERS)
    curvePoints.value = [{ x: 0, y: 0 }, { x: 1, y: 1 }]
    transform.rotate = 0
    Object.assign(crop, { enabled: false, x: 0, y: 0, w: imageData.width, h: imageData.height })
    textItems.value = []
    setBaseImageData(imageData)
    if (keepFaces && detectionBackup) {
      faces.value = faceBackup
      Object.assign(detection, detectionBackup)
    } else {
      clearFaceDetection()
    }
    pushHistory(label, kind, details)
  }

  function applyCroppedData(newImageData) {
    if (!newImageData) return
    cancelBeautyPreview()
    invalidateWatermarkPreview()
    resetFaceParams()
    const w = newImageData.width
    const h = newImageData.height
    setBaseImageData(newImageData)
    resetFiltersAndGeometry(w, h)
    // 裁剪结果已包含画面上的文字像素，因此清空文字对象，避免重复叠加。
    textItems.value = []
    clearFaceDetection()
    markModified()
  }

  function loadImage(src) {
    return new Promise((resolve, reject) => {
      const img = new Image()
      img.onload = () => resolve(img)
      img.onerror = () => reject(new Error('无法读取该图片文件'))
      img.src = src
    })
  }

  return {
    imageSrc, activeTool, filters, curvePoints, transform, crop,
    textItems, watermark, beauty, beautyAll, beautyByFace, beautyTarget, beautyFaceMap, advanced,
    originalImageData, originalBitmap, pristineImageData, previewCanvas,
    hasModified, hasExported, history, historyIndex, canUndo, canRedo, beautyRecords,
    faces, detection, beautyPreviewData, beautyPreviewing, beautyBusy, beautyBaseBlob,
    beautyPreviewKey, beautySessionId, watermarkPreviewActive, watermarkPreviewData,
    watermarkPreviewBlob, watermarkPreviewSignature,
    beautyBaselineParams,
    setCanvasRef, setImage, applyCroppedData,
    addTextItem, removeTextItem,
    pushHistory, undo, redo, resetFilters, resetAll, markModified,
    resetFaceParams, setFaceDetection, clearFaceDetection,
    captureBeautyBaseline, syncBeautySelection, selectBeautyTarget, copyBeautyToAll,
    cancelBeautyPreview, invalidateWatermarkPreview, commitRaster,
  }
}
