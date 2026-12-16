import { reactive, ref, computed } from 'vue'

export function useEditorState() {
  const imageSrc = ref('')           // 用于显示/导出
  const activeTool = ref('upload')
  const history = ref([])
  const historyIndex = ref(-1)

  const originalFile = ref(null)
  const originalBitmap = ref(null)   // ImageBitmap 或 HTMLImageElement
  const originalImageData = ref(null) // 原图 ImageData（预览尺寸）
  const previewCanvas = ref(null)    // CanvasStage 暴露的 canvas ref

  const filters = reactive({
    brightness: 0,
    contrast: 0,
    saturation: 0,
    exposure: 0,
    temperature: 0,
    tint: 0,
  })

  // 裁剪/旋转/文字/水印状态（预览用）
  const crop = reactive({ x: 0, y: 0, width: 0, height: 0, ratio: 'free' })
  const transform = reactive({ rotate: 0 })
  const textOverlay = reactive({ content: '', fontSize: 28, color: '#4A3F2A', x: 40, y: 40, visible: false })
  const watermark = reactive({ text: '星图 XingTu', opacity: 0.35, position: 'bottom-right', visible: false })

  function setCanvasRef(canvas) {
    previewCanvas.value = canvas
  }

  async function setImage(file) {
    if (!file) return
    originalFile.value = file
    const url = URL.createObjectURL(file)
    imageSrc.value = url
    activeTool.value = 'adjust'

    // 加载图片到离屏 canvas，限制预览最大边 1200 防止卡
    const img = await loadImage(url)
    const maxSide = 1200
    const scale = Math.min(1, maxSide / Math.max(img.width, img.height))
    const w = Math.round(img.width * scale)
    const h = Math.round(img.height * scale)

    const off = document.createElement('canvas')
    off.width = w; off.height = h
    const octx = off.getContext('2d')
    octx.drawImage(img, 0, 0, w, h)
    originalImageData.value = octx.getImageData(0, 0, w, h)
    originalBitmap.value = off

    crop.x = 0; crop.y = 0; crop.width = w; crop.height = h
    history.value = []
    historyIndex.value = -1
    pushHistory('upload')
  }

  function pushHistory(label) {
    const snapshot = {
      label,
      filters: { ...filters },
      rotate: transform.rotate,
      crop: { ...crop },
      textOverlay: { ...textOverlay },
      watermark: { ...watermark },
    }
    history.value = history.value.slice(0, historyIndex.value + 1)
    history.value.push(snapshot)
    historyIndex.value = history.value.length - 1
  }

  function applyHistory(snapshot) {
    Object.assign(filters, snapshot.filters)
    transform.rotate = snapshot.rotate
    Object.assign(crop, snapshot.crop)
    Object.assign(textOverlay, snapshot.textOverlay)
    Object.assign(watermark, snapshot.watermark)
  }

  function undo() {
    if (historyIndex.value > 0) {
      historyIndex.value--
      applyHistory(history.value[historyIndex.value])
    }
  }

  function redo() {
    if (historyIndex.value < history.value.length - 1) {
      historyIndex.value++
      applyHistory(history.value[historyIndex.value])
    }
  }

  function resetFilters() {
    filters.brightness = 0
    filters.contrast = 0
    filters.saturation = 0
    filters.exposure = 0
    filters.temperature = 0
    filters.tint = 0
    transform.rotate = 0
    pushHistory('reset-filters')
  }

  function resetAll() {
    resetFilters()
    textOverlay.visible = false
    watermark.visible = false
    pushHistory('reset-all')
  }

  // 导出当前 canvas 为 Blob
  async function exportCurrentBlob(type = 'image/jpeg', quality = 0.9) {
    const canvas = previewCanvas.value
    if (!canvas) return null
    return new Promise(resolve => canvas.toBlob(resolve, type, quality))
  }

  function loadImage(src) {
    return new Promise((resolve, reject) => {
      const img = new Image()
      img.onload = () => resolve(img)
      img.onerror = reject
      img.src = src
    })
  }

  return {
    imageSrc, activeTool, filters, crop, transform, textOverlay, watermark,
    originalImageData, originalBitmap, previewCanvas,
    history, historyIndex,
    setCanvasRef, setImage, pushHistory, undo, redo,
    resetFilters, resetAll, exportCurrentBlob,
  }
}