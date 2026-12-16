import { reactive, ref } from 'vue'

export function useEditorState() {
  const imageSrc = ref('')
  const activeTool = ref('upload')
  const history = ref([])
  const historyIndex = ref(-1)

  const originalFile = ref(null)
  const originalBitmap = ref(null)
  const originalImageData = ref(null)
  const previewCanvas = ref(null)

  const filters = reactive({
    brightness: 0, contrast: 0, saturation: 0,
    exposure: 0, temperature: 0, tint: 0,
    lightness: 0, hue: 0, hslSat: 0, hslLight: 0,
  })
  const curves = reactive({ preset: 'linear' })

  const transform = reactive({ rotate: 0 })

  const crop = reactive({
    enabled: false,
    x: 0, y: 0, w: 0, h: 0,
    ratio: 'free',
  })

  const textOverlay = reactive({
    content: '', fontSize: 32, color: '#4A3F2A',
    x: 40, y: 60, visible: false,
  })

  const watermark = reactive({
    text: '星图 XingTu', opacity: 0.35,
    position: 'bottom-right', visible: false,
  })

  function setCanvasRef(canvas) { previewCanvas.value = canvas }

  async function setImage(file) {
    if (!file) return
    originalFile.value = file
    const url = URL.createObjectURL(file)
    imageSrc.value = url
    activeTool.value = 'adjust'
    const img = await loadImage(url)
    await loadImageToState(img)
    pushHistory('upload')
  }

  async function loadImageToState(img) {
    const maxSide = 1200
    const scale = Math.min(1, maxSide / Math.max(img.width, img.height))
    const w = Math.round(img.width * scale)
    const h = Math.round(img.height * scale)
    const off = document.createElement('canvas')
    off.width = w; off.height = h
    off.getContext('2d').drawImage(img, 0, 0, w, h)
    originalImageData.value = off.getContext('2d').getImageData(0, 0, w, h)
    originalBitmap.value = off
    crop.x = 0; crop.y = 0; crop.w = w; crop.h = h; crop.enabled = false
    transform.rotate = 0
  }

  async function setImageFromBlob(blob) {
    const url = URL.createObjectURL(blob)
    imageSrc.value = url
    const img = await loadImage(url)
    await loadImageToState(img)
  }

  function pushHistory(label) {
    const snapshot = {
      label,
      filters: { ...filters },
      curves: { ...curves },
      transform: { ...transform },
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
    Object.assign(curves, snapshot.curves)
    Object.assign(transform, snapshot.transform)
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
    filters.brightness = 0; filters.contrast = 0; filters.saturation = 0
    filters.exposure = 0; filters.temperature = 0; filters.tint = 0
    filters.lightness = 0; filters.hue = 0; filters.hslSat = 0; filters.hslLight = 0
    curves.preset = 'linear'
    transform.rotate = 0
    pushHistory('reset-filters')
  }

  function resetAll() {
    resetFilters()
    textOverlay.visible = false
    watermark.visible = false
    crop.enabled = false
    pushHistory('reset-all')
  }

  async function exportCurrentBlob(type = 'image/jpeg', quality = 0.92) {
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
    imageSrc, activeTool, filters, curves, transform, crop, textOverlay, watermark,
    originalImageData, originalBitmap, previewCanvas,
    history, historyIndex,
    setCanvasRef, setImage, setImageFromBlob, pushHistory, undo, redo,
    resetFilters, resetAll, exportCurrentBlob,
  }
}