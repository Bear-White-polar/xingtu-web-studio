<template>
  <main class="stage">
    <input ref="fileInput" type="file" accept="image/*" class="hidden-input" @change="onFileChange" />

    <div v-if="!originalBitmap" class="canvas-placeholder"
         @click="fileInput.click()" @dragover.prevent @drop.prevent="onDrop">
      <span class="big-star">★</span>
      <p>点击或拖拽上传图片，开始星图修图</p>
    </div>

    <div v-else class="canvas-wrapper">
      <div class="canvas-holder">
        <canvas ref="canvasRef" class="preview-canvas"
                @pointerdown="onPointerDown" @pointermove="onPointerMove" @pointerup="onPointerUp" />
        <div v-if="activeTool === 'crop' && crop.enabled"
             class="crop-box" :style="cropBoxStyle"
             @pointerdown.stop="onCropDown('move', $event)">
          <span v-for="dir in corners" :key="dir" class="crop-handle" :class="dir"
                @pointerdown.stop="onCropDown(dir, $event)" />
        </div>
      </div>
    </div>
  </main>
</template>

<script setup>
import { ref, computed, watch, nextTick, onMounted } from 'vue'
import { applyPixelFilters } from '../utils/pixelFilters'

const props = defineProps({
  originalImageData: Object,
  originalBitmap: Object,
  filters: Object,
  curvePoints: Array,
  transform: Object,
  crop: Object,
  textItems: Array,
  watermark: Object,
  activeTool: String,
})
const emit = defineEmits(['file-select', 'canvas-ready', 'push-history'])

const fileInput = ref(null)
const canvasRef = ref(null)
const corners = ['nw', 'ne', 'sw', 'se']

const cropBoxStyle = computed(() => {
  const canvas = canvasRef.value
  if (!canvas || !props.crop) return {}
  const rect = canvas.getBoundingClientRect()
  const scaleX = rect.width / canvas.width
  const scaleY = rect.height / canvas.height
  return {
    left: `${props.crop.x * scaleX}px`,
    top: `${props.crop.y * scaleY}px`,
    width: `${props.crop.w * scaleX}px`,
    height: `${props.crop.h * scaleY}px`,
  }
})

function onFileChange(e) {
  const file = e.target.files?.[0]
  if (file) emit('file-select', file)
  e.target.value = ''
}
function onDrop(e) {
  const file = e.dataTransfer.files?.[0]
  if (file && file.type.startsWith('image/')) emit('file-select', file)
}

// 文字拖动：归一化坐标
let draggingItem = null
let dragOffset = { x: 0, y: 0 }

function onPointerDown(e) {
  const canvas = canvasRef.value
  if (!canvas) return
  const rect = canvas.getBoundingClientRect()
  const scaleX = canvas.width / rect.width
  const scaleY = canvas.height / rect.height
  const px = (e.clientX - rect.left) * scaleX
  const py = (e.clientY - rect.top) * scaleY

  const items = [...(props.textItems || [])].reverse()
  for (const item of items) {
    if (!item.visible) continue
    const ctx = canvas.getContext('2d')
    ctx.font = `${item.fontSize}px "Microsoft YaHei"`
    const w = ctx.measureText(item.content).width
    const h = item.fontSize
    const ix = item.x * canvas.width
    const iy = item.y * canvas.height
    if (px >= ix && px <= ix + w && py >= iy && py <= iy + h) {
      draggingItem = item
      dragOffset = { x: px - ix, y: py - iy }
      canvas.setPointerCapture(e.pointerId)
      break
    }
  }
}

function onPointerMove(e) {
  if (!draggingItem) return
  const canvas = canvasRef.value
  const rect = canvas.getBoundingClientRect()
  const scaleX = canvas.width / rect.width
  const scaleY = canvas.height / rect.height
  const px = (e.clientX - rect.left) * scaleX
  const py = (e.clientY - rect.top) * scaleY
  draggingItem.x = Math.max(0, Math.min(1, (px - dragOffset.x) / canvas.width))
  draggingItem.y = Math.max(0, Math.min(1, (py - dragOffset.y) / canvas.height))
}

function onPointerUp() {
  if (draggingItem) {
    draggingItem = null
    emit('push-history', 'move-text')
  }
}

// 裁剪框拖拽
let cropDrag = null
function onCropDown(dir, e) {
  const canvas = canvasRef.value
  const rect = canvas.getBoundingClientRect()
  cropDrag = {
    dir,
    startX: e.clientX,
    startY: e.clientY,
    orig: { ...props.crop },
    scaleX: canvas.width / rect.width,
    scaleY: canvas.height / rect.height,
  }
  window.addEventListener('pointermove', onCropMove)
  window.addEventListener('pointerup', onCropUp, { once: true })
}
function onCropMove(e) {
  if (!cropDrag) return
  const dx = (e.clientX - cropDrag.startX) * cropDrag.scaleX
  const dy = (e.clientY - cropDrag.startY) * cropDrag.scaleY
  const c = props.crop
  const o = cropDrag.orig
  if (cropDrag.dir === 'move') {
    c.x = Math.max(0, Math.min(canvasRef.value.width - o.w, o.x + dx))
    c.y = Math.max(0, Math.min(canvasRef.value.height - o.h, o.y + dy))
  } else {
    if (cropDrag.dir.includes('e')) c.w = Math.max(20, o.w + dx)
    if (cropDrag.dir.includes('s')) c.h = Math.max(20, o.h + dy)
    if (cropDrag.dir.includes('w')) {
      const newX = Math.max(0, o.x + dx)
      c.w = o.w + (o.x - newX); c.x = newX
    }
    if (cropDrag.dir.includes('n')) {
      const newY = Math.max(0, o.y + dy)
      c.h = o.h + (o.y - newY); c.y = newY
    }
  }
}
function onCropUp() {
  window.removeEventListener('pointermove', onCropMove)
  cropDrag = null
  emit('push-history', 'crop')
}

// 核心渲染
function render() {
  const canvas = canvasRef.value
  const srcData = props.originalImageData
  if (!canvas || !srcData) return

  // 1. 像素滤镜
  const work = new ImageData(new Uint8ClampedArray(srcData.data), srcData.width, srcData.height)
  applyPixelFilters(work, props.filters, props.curvePoints)
  const off1 = document.createElement('canvas')
  off1.width = srcData.width; off1.height = srcData.height
  off1.getContext('2d').putImageData(work, 0, 0)

  // 2. 旋转
  const angle = props.transform?.rotate || 0
  let rotated = off1
  if (angle % 360 !== 0) {
    const rad = (angle * Math.PI) / 180
    const c = Math.abs(Math.cos(rad)), s = Math.abs(Math.sin(rad))
    const rw = Math.round(srcData.width * c + srcData.height * s)
    const rh = Math.round(srcData.width * s + srcData.height * c)
    const offR = document.createElement('canvas')
    offR.width = rw; offR.height = rh
    const rctx = offR.getContext('2d')
    rctx.translate(rw / 2, rh / 2)
    rctx.rotate(rad)
    rctx.drawImage(off1, -srcData.width / 2, -srcData.height / 2)
    rotated = offR
  }

  // 3. 裁剪
  const crop = props.crop
  let finalCanvas = rotated
  if (crop?.enabled) {
    const offC = document.createElement('canvas')
    offC.width = Math.max(1, Math.round(crop.w))
    offC.height = Math.max(1, Math.round(crop.h))
    offC.getContext('2d').drawImage(rotated, crop.x, crop.y, crop.w, crop.h, 0, 0, crop.w, crop.h)
    finalCanvas = offC
  }

  canvas.width = finalCanvas.width
  canvas.height = finalCanvas.height
  const ctx = canvas.getContext('2d')
  ctx.drawImage(finalCanvas, 0, 0)

  // 4. 文字（每次只画一次，归一化坐标）
  if (props.textItems?.length) {
    ctx.save()
    ctx.textBaseline = 'top'
    props.textItems.forEach(item => {
      if (!item.visible || !item.content) return
      ctx.font = `${item.fontSize}px "Microsoft YaHei"`
      ctx.fillStyle = item.color
      const x = item.x * canvas.width
      const y = item.y * canvas.height
      ctx.fillText(item.content, x, y)
    })
    ctx.restore()
  }

  // 5. 水印
  if (props.watermark?.visible && props.watermark.text) {
    ctx.save()
    ctx.globalAlpha = props.watermark.opacity
    ctx.font = `18px "Microsoft YaHei"`
    ctx.fillStyle = '#4A3F2A'
    const m = ctx.measureText(props.watermark.text)
    let wx = canvas.width - m.width - 16
    let wy = canvas.height - 16
    if (props.watermark.position.includes('left')) wx = 16
    if (props.watermark.position.includes('top')) wy = 28
    ctx.fillText(props.watermark.text, wx, wy)
    ctx.restore()
  }
}

watch(
  () => [props.transform?.rotate, props.originalImageData],
  () => {
    nextTick(() => {
      const canvas = canvasRef.value
      if (canvas && props.crop && !props.crop.enabled) {
        props.crop.x = 0
        props.crop.y = 0
        props.crop.w = canvas.width
        props.crop.h = canvas.height
      }
    })
  },
  { immediate: true }
)

watch(
  () => [
    props.originalImageData,
    props.filters?.brightness, props.filters?.contrast, props.filters?.saturation,
    props.filters?.exposure, props.filters?.temperature, props.filters?.tint,
    props.filters?.lightness, props.filters?.hue, props.filters?.hslSat, props.filters?.hslLight,
    props.curvePoints, props.transform?.rotate,
    props.crop?.x, props.crop?.y, props.crop?.w, props.crop?.h, props.crop?.enabled,
    props.textItems, props.watermark?.text, props.watermark?.opacity,
    props.watermark?.position, props.watermark?.visible,
  ],
  () => nextTick(render),
  { deep: true }
)

onMounted(() => {
  if (canvasRef.value) emit('canvas-ready', canvasRef.value)
  render()
})

// 生成当前滤镜+旋转+裁剪后的纯图像数据（不含文字、水印）
function getCroppedImageData() {
  const srcData = props.originalImageData
  if (!srcData) return null

  const work = new ImageData(new Uint8ClampedArray(srcData.data), srcData.width, srcData.height)
  applyPixelFilters(work, props.filters, props.curvePoints)

  const off1 = document.createElement('canvas')
  off1.width = srcData.width
  off1.height = srcData.height
  off1.getContext('2d').putImageData(work, 0, 0)

  const angle = props.transform?.rotate || 0
  let rotated = off1
  if (angle % 360 !== 0) {
    const rad = (angle * Math.PI) / 180
    const c = Math.abs(Math.cos(rad))
    const s = Math.abs(Math.sin(rad))
    const rw = Math.round(srcData.width * c + srcData.height * s)
    const rh = Math.round(srcData.width * s + srcData.height * c)
    const offR = document.createElement('canvas')
    offR.width = rw
    offR.height = rh
    const rctx = offR.getContext('2d')
    rctx.translate(rw / 2, rh / 2)
    rctx.rotate(rad)
    rctx.drawImage(off1, -srcData.width / 2, -srcData.height / 2)
    rotated = offR
  }

  const crop = props.crop
  let result = rotated
  if (crop?.enabled) {
    const offC = document.createElement('canvas')
    offC.width = Math.max(1, Math.round(crop.w))
    offC.height = Math.max(1, Math.round(crop.h))
    offC.getContext('2d').drawImage(
      rotated,
      crop.x, crop.y, crop.w, crop.h,
      0, 0, crop.w, crop.h
    )
    result = offC
  }

  return result.getContext('2d').getImageData(0, 0, result.width, result.height)
}

defineExpose({ getCroppedImageData })
</script>

<style scoped>
.stage { flex: 1; background: var(--bg-canvas); display: flex; align-items: center; justify-content: center; padding: 24px; min-width: 0; position: relative; }
.hidden-input { display: none; }
.canvas-placeholder { display: flex; flex-direction: column; align-items: center; gap: 12px; color: var(--text-muted); cursor: pointer; padding: 40px; border: 2px dashed var(--border-color); border-radius: var(--radius-md); }
.big-star { font-size: 48px; color: var(--star-yellow-soft); }
.canvas-wrapper { max-width: 100%; max-height: 100%; display: flex; align-items: center; justify-content: center; }
.canvas-holder { position: relative; display: inline-block; }
.preview-canvas { max-width: 100%; max-height: calc(100vh - 56px - 48px); border-radius: 8px; box-shadow: 0 8px 24px rgba(0,0,0,.12); display: block; }
.crop-box { position: absolute; border: 2px dashed var(--star-yellow); background: rgba(255,201,60,.1); cursor: move; }
.crop-handle { position: absolute; width: 12px; height: 12px; background: var(--star-yellow); border-radius: 2px; }
.crop-handle.nw { left: -6px; top: -6px; cursor: nwse-resize; }
.crop-handle.ne { right: -6px; top: -6px; cursor: nesw-resize; }
.crop-handle.sw { left: -6px; bottom: -6px; cursor: nesw-resize; }
.crop-handle.se { right: -6px; bottom: -6px; cursor: nwse-resize; }
</style>