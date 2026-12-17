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

  const hasModified = ref(false)
  const hasExported = ref(false)

  // 美颜基底
  const beautyBaseBlob = ref(null)
  const beautyApplied = ref(false)

  // 高级功能基底与当前激活类型
  const advancedBaseBlob = ref(null)
  const activeAdvancedType = ref(null)

  const filters = reactive({
    brightness: 0, contrast: 0, saturation: 0,
    exposure: 0, temperature: 0, tint: 0,
    lightness: 0, hue: 0, hslSat: 0, hslLight: 0,
  })

  // 曲线控制点：0~1 归一化坐标
  const curvePoints = ref([
    { x: 0, y: 0 },
    { x: 1, y: 1 },
  ])

  const transform = reactive({ rotate: 0 })

  const crop = reactive({
    enabled: false,
    x: 0, y: 0, w: 0, h: 0,
  })

  // 文字对象数组：坐标用 0~1 归一化
  const textItems = ref([])
  let textId = 1

  // 美颜等级：1~5
  const beauty = reactive({
    smoothLevel: 3,
  })

  // 高级功能参数：对应 B 同学后端接口
  const advanced = reactive({
    dehazeStrength: 0.75, // 0~1
    sharpenAmount: 1.0,   // 0~5
    smoothLevel: 1,       // 1~5
  })

  // 水印状态（参数已固定在后端，前端只保留结构避免旧引用报错）
  const watermark = reactive({
    text: 'Xingtu 醒图工坊',
    opacity: 100,
    position: 'bottom-right',
    visible: false,
  })

  function setCanvasRef(canvas) { previewCanvas.value = canvas }

  function clearAdvancedBase() {
    advancedBaseBlob.value = null
    activeAdvancedType.value = null
    beautyBaseBlob.value = null
    beautyApplied.value = false
  }

  async function setImage(file) {
    if (!file) return
    originalFile.value = file
    const url = URL.createObjectURL(file)
    imageSrc.value = url
    activeTool.value = 'adjust'
    const img = await loadImage(url)
    await loadImageToState(img)
    resetEditorData()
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

  function resetEditorData() {
    filters.brightness = 0; filters.contrast = 0; filters.saturation = 0
    filters.exposure = 0; filters.temperature = 0; filters.tint = 0
    filters.lightness = 0; filters.hue = 0; filters.hslSat = 0; filters.hslLight = 0
    curvePoints.value = [{ x: 0, y: 0 }, { x: 1, y: 1 }]
    textItems.value = []
    watermark.visible = false
    crop.enabled = false
    hasModified.value = false
    hasExported.value = false
    beauty.smoothLevel = 3
    advanced.dehazeStrength = 0.75
    advanced.sharpenAmount = 1.0
    advanced.smoothLevel = 1
    clearAdvancedBase()
  }

  async function setImageFromBlob(blob) {
    const url = URL.createObjectURL(blob)
    imageSrc.value = url
    const img = await loadImage(url)
    await loadImageToState(img)
    hasModified.value = true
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
    hasModified.value = true
  }

  function removeTextItem(id) {
    textItems.value = textItems.value.filter(t => t.id !== id)
    hasModified.value = true
  }

  function markModified() {
    hasModified.value = true
    hasExported.value = false
  }

  function cloneImageData(imgData) {
    if (!imgData) return null
    return new ImageData(
      new Uint8ClampedArray(imgData.data),
      imgData.width,
      imgData.height
    )
  }

  function pushHistory(label, options = {}) {
    const snapshot = {
      label,
      filters: { ...filters },
      curvePoints: JSON.parse(JSON.stringify(curvePoints.value)),
      transform: { ...transform },
      crop: { ...crop },
      textItems: JSON.parse(JSON.stringify(textItems.value)),
      watermark: { ...watermark },
      advancedType: activeAdvancedType.value,
      imageData: options.keepImage ? cloneImageData(originalImageData.value) : null,
    }
    history.value = history.value.slice(0, historyIndex.value + 1)
    history.value.push(snapshot)
    historyIndex.value = history.value.length - 1
    markModified()
  }

  function applyHistory(snapshot) {
    Object.assign(filters, snapshot.filters)
    curvePoints.value = JSON.parse(JSON.stringify(snapshot.curvePoints))
    Object.assign(transform, snapshot.transform)
    Object.assign(crop, snapshot.crop)
    textItems.value = JSON.parse(JSON.stringify(snapshot.textItems))
    Object.assign(watermark, snapshot.watermark)
    activeAdvancedType.value = snapshot.advancedType ?? null

    if (snapshot.imageData) {
      originalImageData.value = new ImageData(
        new Uint8ClampedArray(snapshot.imageData.data),
        snapshot.imageData.width,
        snapshot.imageData.height
      )
      const off = document.createElement('canvas')
      off.width = snapshot.imageData.width
      off.height = snapshot.imageData.height
      off.getContext('2d').putImageData(originalImageData.value, 0, 0)
      originalBitmap.value = off
    }

    // 历史回退后，高级基底失效
    advancedBaseBlob.value = null
    beautyBaseBlob.value = null
    beautyApplied.value = false
    markModified()
  }

  function undo() {
    if (historyIndex.value > 0) {
      historyIndex.value--
      applyHistory(history.value[historyIndex.value])
      markModified()
    }
  }

  function redo() {
    if (historyIndex.value < history.value.length - 1) {
      historyIndex.value++
      applyHistory(history.value[historyIndex.value])
      markModified()
    }
  }

  function resetFilters() {
    filters.brightness = 0; filters.contrast = 0; filters.saturation = 0
    filters.exposure = 0; filters.temperature = 0; filters.tint = 0
    filters.lightness = 0; filters.hue = 0; filters.hslSat = 0; filters.hslLight = 0
    curvePoints.value = [{ x: 0, y: 0 }, { x: 1, y: 1 }]
    transform.rotate = 0
    clearAdvancedBase()
    pushHistory('reset-filters')
  }

  function resetAll() {
    resetFilters()
    textItems.value = []
    watermark.visible = false
    crop.enabled = false
    pushHistory('reset-all')
    clearAdvancedBase()
  }

  async function exportCurrentBlob(type = 'image/jpeg', quality = 0.92) {
    const canvas = previewCanvas.value
    if (!canvas) return null
    return new Promise(resolve => {
      canvas.toBlob(blob => {
        hasExported.value = true
        resolve(blob)
      }, type, quality)
    })
  }

  function loadImage(src) {
    return new Promise((resolve, reject) => {
      const img = new Image()
      img.onload = () => resolve(img)
      img.onerror = reject
      img.src = src
    })
  }

  function applyCroppedData(newImageData) {
    originalImageData.value = newImageData

    const off = document.createElement('canvas')
    off.width = newImageData.width
    off.height = newImageData.height
    off.getContext('2d').putImageData(newImageData, 0, 0)
    originalBitmap.value = off

    // 裁剪/旋转后的像素已烘进新原图，重置变换与调色参数，防止重复叠加
    filters.brightness = 0
    filters.contrast = 0
    filters.saturation = 0
    filters.exposure = 0
    filters.temperature = 0
    filters.tint = 0
    filters.lightness = 0
    filters.hue = 0
    filters.hslSat = 0
    filters.hslLight = 0
    curvePoints.value = [{ x: 0, y: 0 }, { x: 1, y: 1 }]

    transform.rotate = 0
    crop.enabled = false
    crop.x = 0
    crop.y = 0
    crop.w = newImageData.width
    crop.h = newImageData.height

    clearAdvancedBase()
    markModified()
  }

  return {
    imageSrc, activeTool, filters, curvePoints, transform, crop,
    textItems, watermark, beauty, advanced,
    activeAdvancedType, advancedBaseBlob,
    originalImageData, originalBitmap, previewCanvas,
    hasModified, hasExported,
    history, historyIndex, beautyBaseBlob, beautyApplied,
    setCanvasRef, setImage, setImageFromBlob, applyCroppedData,
    addTextItem, removeTextItem,
    pushHistory, undo, redo, resetFilters, resetAll, exportCurrentBlob,
    markModified, clearAdvancedBase,
  }
}