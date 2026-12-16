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
        <!-- 裁剪框 -->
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
  curves: Object,
  transform: Object,
  crop: Object,
  textOverlay: Object,
  watermark: Object,
  activeTool: String,
})
const emit = defineEmits(['file-select', 'canvas-ready', 'push-history'])

const fileInput = ref(null)
const canvasRef = ref(null)
const corners = ['nw', 'ne', 'sw', 'se']

const cropBoxStyle = computed(() => {
  if (!canvasRef.value || !props.crop) return {}
  const scaleX = canvasRef.value.clientWidth / canvasRef.value.width
  const scaleY = canvasRef.value.clientHeight / canvasRef.value.height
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

// 拖拽文字
let draggingText = false
let dragOffset = { x: 0, y: 0 }

function onPointerDown(e) {
  const canvas = canvasRef.value
  if (!canvas || !props.textOverlay?.visible) return
  const rect = canvas.getBoundingClientRect()
  const scaleX = canvas.width / rect.width
  const scaleY = canvas.height / rect.height
  const px = (e.clientX - rect.left) * scaleX
  const py = (e.clientY - rect.top) * scaleY
  const ctx = canvas.getContext('2d')
  ctx.font = `${props.textOverlay.fontSize}px "Microsoft YaHei"`
  const w = ctx.measureText(props.textOverlay.content).width
  const h = props.textOverlay.fontSize
  if (px >= props.textOverlay.x && px <= props.textOverlay.x + w &&
      py >= props.textOverlay.y - h && py <= props.textOverlay.y + 8) {
    draggingText = true
    dragOffset = { x: px - props.textOverlay.x, y: py - props.textOverlay.y }
    canvas.setPointerCapture(e.pointerId)
  }
}
function onPointerMove(e) {
  if (!draggingText) return
  const canvas = canvasRef.value
  const rect = canvas.getBoundingClientRect()
  const scaleX = canvas.width / rect.width
  const scaleY = canvas.height / rect.height
  const px = (e.clientX - rect.left) * scaleX
  const py = (e.clientY - rect.top) * scaleY
  props.textOverlay.x = Math.max(0, px - dragOffset.x)
  props.textOverlay.y = Math.max(0, py - dragOffset.y)
}
function onPointerUp(e) {
  if (draggingText) {
    draggingText = false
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

  // 1. 像素滤镜处理
  const work = new ImageData(new Uint8ClampedArray(srcData.data), srcData.width, srcData.height)
  applyPixelFilters(work, props.filters, props.curves?.preset || 'linear')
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

  // 4. 输出到预览 canvas
  canvas.width = finalCanvas.width
  canvas.height = finalCanvas.height
  const ctx = canvas.getContext('2d')
  ctx.drawImage(finalCanvas, 0, 0)

  // 5. 文字
  if (props.textOverlay?.visible && props.textOverlay.content) {
    ctx.save()
    ctx.font = `${props.textOverlay.fontSize}px "Microsoft YaHei"`
    ctx.fillStyle = props.textOverlay.color
    ctx.textBaseline = 'top'
    ctx.fillText(props.textOverlay.content, props.textOverlay.x, props.textOverlay.y)
    ctx.restore()
  }

  // 6. 水印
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
  () => [
    props.originalImageData,
    props.filters?.brightness, props.filters?.contrast, props.filters?.saturation,
    props.filters?.exposure, props.filters?.temperature, props.filters?.tint,
    props.filters?.lightness, props.filters?.hue, props.filters?.hslSat, props.filters?.hslLight,
    props.curves?.preset, props.transform?.rotate,
    props.crop?.x, props.crop?.y, props.crop?.w, props.crop?.h, props.crop?.enabled,
    props.textOverlay?.content, props.textOverlay?.fontSize, props.textOverlay?.color,
    props.textOverlay?.x, props.textOverlay?.y, props.textOverlay?.visible,
    props.watermark?.text, props.watermark?.opacity, props.watermark?.position, props.watermark?.visible,
  ],
  () => nextTick(render),
  { deep: true }
)

onMounted(() => {
  if (canvasRef.value) emit('canvas-ready', canvasRef.value)
  render()
})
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