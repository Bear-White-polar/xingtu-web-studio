<template>
  <main class="stage" :class="{ 'is-busy': busy }">
    <input ref="fileInput" type="file" accept="image/*" class="hidden-input" @change="onFileChange" />

    <div v-if="!originalBitmap" class="canvas-placeholder"
         @click="fileInput.click()" @dragover.prevent @drop.prevent="onDrop">
      <span class="big-star">★</span>
      <p>点击或拖拽上传图片，开始醒图修图</p>
      <small>JPEG / PNG / WebP · 建议使用光线均匀的正面人像体验人脸美颜</small>
    </div>

    <div v-else class="stage-viewport">
      <div class="canvas-wrapper">
        <div class="canvas-holder">
          <canvas ref="canvasRef" class="preview-canvas"
                  :class="{ 'is-preview': Boolean(previewImageData) }"
                  @pointerdown="onPointerDown" @pointermove="onPointerMove" @pointerup="onPointerUp" />
          <div v-if="activeTool === 'crop' && crop.enabled"
               class="crop-box" :style="cropBoxStyle"
               @pointerdown.stop="onCropDown('move', $event)">
            <span v-for="dir in corners" :key="dir" class="crop-handle" :class="dir"
                  @pointerdown.stop="onCropDown(dir, $event)" />
          </div>
          <div v-if="faces.length" class="face-layer" aria-label="人脸检测结果">
            <div v-for="(face, index) in faces" :key="face.id || index"
                 class="face-box" :style="faceBoxStyle(face)">
              <span class="face-tag">人脸 {{ index + 1 }} <small>{{ Math.round((face.score || 0) * 100) }}%</small></span>
            </div>
          </div>
        </div>
      </div>
      <div v-if="faces.length" class="detect-caption">
        <span class="caption-dot" />已框出 {{ faces.length }} 张人脸 · 检测框仅用于预览，不会进入导出图片
      </div>
    </div>

    <div v-if="busy" class="busy-pill" role="status">
      <span class="spinner" />{{ busyText || '处理中…' }}
    </div>
  </main>
</template>

<script setup>
import { ref, computed, watch, nextTick, onMounted } from 'vue'
import { applyPixelFilters } from '../utils/pixelFilters'
import { imageDataToCanvas } from '../composables/useEditorState'

const props = defineProps({
  originalImageData: Object,
  originalBitmap: Object,
  filters: Object,
  curvePoints: Array,
  transform: Object,
  crop: Object,
  textItems: Array,
  activeTool: String,
  previewImageData: Object,
  faces: { type: Array, default: () => [] },
  detection: { type: Object, default: () => ({}) },
  busy: Boolean,
  busyText: String,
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

function faceBoxStyle(face) {
  const width = props.detection?.width || canvasRef.value?.width || 1
  const height = props.detection?.height || canvasRef.value?.height || 1
  const box = face.box || {}
  return {
    left: `${(box.x / width) * 100}%`,
    top: `${(box.y / height) * 100}%`,
    width: `${(box.width / width) * 100}%`,
    height: `${(box.height / height) * 100}%`,
  }
}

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
  if (!canvas || props.previewImageData) return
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
    if (cropDrag.dir.includes('e')) c.w = Math.max(20, Math.min(canvasRef.value.width - c.x, o.w + dx))
    if (cropDrag.dir.includes('s')) c.h = Math.max(20, Math.min(canvasRef.value.height - c.y, o.h + dy))
    if (cropDrag.dir.includes('w')) {
      const newX = Math.max(0, Math.min(o.x + o.w - 20, o.x + dx))
      c.w = o.w + (o.x - newX)
      c.x = newX
    }
    if (cropDrag.dir.includes('n')) {
      const newY = Math.max(0, Math.min(o.y + o.h - 20, o.y + dy))
      c.h = o.h + (o.y - newY)
      c.y = newY
    }
  }
}
function onCropUp() {
  window.removeEventListener('pointermove', onCropMove)
  cropDrag = null
  // 边拖边改时可用浮点计算保持顺滑；松手后吸附到整像素，保证拉回原边界时
  // 裁剪尺寸与原始画布严格一致，不会因 839.99 像素产生重采样或缩小。
  const canvas = canvasRef.value
  if (canvas && props.crop) {
    const c = props.crop
    c.x = Math.max(0, Math.min(canvas.width - 1, Math.round(c.x)))
    c.y = Math.max(0, Math.min(canvas.height - 1, Math.round(c.y)))
    c.w = Math.max(1, Math.min(canvas.width - c.x, Math.round(c.w)))
    c.h = Math.max(1, Math.min(canvas.height - c.y, Math.round(c.h)))
  }
  emit('push-history', 'crop')
}

/**
 * 已确认底图 + 即时滤镜/旋转/裁剪/文字。这里从不读取预览出的像素，
 * 因此检测、试调和导出始终从同一份已确认状态取基底。
 *
 * 关键：applyCrop 默认是 false。裁剪框只是固定全图之上的选区和遮罩，
 * 只有用户明确点“应用裁剪”时才把选区烘焙成新底图，拖框不会缩放原图。
 */
function buildCommittedCanvas({ includeText = true, applyCrop = false } = {}) {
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
  let finalCanvas = rotated
  if (applyCrop && crop?.enabled) {
    const offC = document.createElement('canvas')
    offC.width = Math.max(1, Math.round(crop.w))
    offC.height = Math.max(1, Math.round(crop.h))
    offC.getContext('2d').drawImage(rotated, crop.x, crop.y, crop.w, crop.h, 0, 0, crop.w, crop.h)
    finalCanvas = offC
  }

  const ctx = finalCanvas.getContext('2d')
  if (includeText && props.textItems?.length) {
    ctx.save()
    ctx.textBaseline = 'top'
    props.textItems.forEach(item => {
      if (!item.visible || !item.content) return
      ctx.font = `${item.fontSize}px "Microsoft YaHei"`
      ctx.fillStyle = item.color
      ctx.fillText(item.content, item.x * finalCanvas.width, item.y * finalCanvas.height)
    })
    ctx.restore()
  }
  return finalCanvas
}

function render() {
  const canvas = canvasRef.value
  if (!canvas || !props.originalImageData) return
  const display = props.previewImageData
    ? imageDataToCanvas(props.previewImageData)
    : buildCommittedCanvas()
  if (!display) return
  const ctx = canvas.getContext('2d')
  canvas.width = display.width
  canvas.height = display.height
  ctx.drawImage(display, 0, 0)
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
  { immediate: true },
)

watch(
  () => [
    props.originalImageData,
    props.previewImageData,
    props.filters?.brightness, props.filters?.contrast, props.filters?.saturation,
    props.filters?.exposure, props.filters?.temperature, props.filters?.tint,
    props.filters?.lightness, props.filters?.hue, props.filters?.hslSat, props.filters?.hslLight,
    props.curvePoints, props.transform?.rotate,
    props.crop?.x, props.crop?.y, props.crop?.w, props.crop?.h, props.crop?.enabled,
    props.textItems,
  ],
  () => nextTick(render),
  { deep: true },
)

onMounted(() => {
  if (canvasRef.value) emit('canvas-ready', canvasRef.value)
  render()
})

function getCommittedImageData(options = {}) {
  const canvas = buildCommittedCanvas(options)
  if (!canvas) return null
  return canvas.getContext('2d').getImageData(0, 0, canvas.width, canvas.height)
}

function getCroppedImageData() {
  // 应用裁剪：把当前旋转后的完整画面连同文字按框裁出，作为新的已确认底图。
  const canvas = buildCommittedCanvas({ includeText: true, applyCrop: true })
  if (!canvas) return null
  return canvas.getContext('2d').getImageData(0, 0, canvas.width, canvas.height)
}

defineExpose({ getCommittedImageData, getCroppedImageData })
</script>

<style scoped>
.stage { flex: 1; background: var(--bg-canvas); display: flex; align-items: center; justify-content: center; padding: 28px 30px 46px; min-width: 0; position: relative; overflow: hidden; }
.hidden-input { display: none; }
.canvas-placeholder { display: flex; flex-direction: column; align-items: center; gap: 12px; color: var(--text-muted); cursor: pointer; padding: 48px 58px; border: 2px dashed var(--border-strong); border-radius: 22px; background: rgba(255,253,245,.66); text-align: center; max-width: 480px; }
.canvas-placeholder p { font-size: 17px; color: var(--text-main); }
.canvas-placeholder small { font-size: 12px; line-height: 1.7; }
.big-star { font-size: 54px; color: var(--star-yellow); filter: drop-shadow(0 6px 10px rgba(222,160,20,.24)); }
.stage-viewport { width: 100%; height: 100%; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 14px; min-height: 0; }
.canvas-wrapper { max-width: 100%; min-height: 0; flex: 0 1 auto; display: flex; align-items: center; justify-content: center; }
.canvas-holder { position: relative; display: inline-block; line-height: 0; border-radius: 12px; box-shadow: 0 22px 55px rgba(63,45,14,.19), 0 3px 10px rgba(63,45,14,.10); }
.preview-canvas { max-width: 100%; max-height: calc(100vh - 56px - 130px); width: auto; height: auto; border-radius: 12px; display: block; touch-action: none; }
.preview-canvas.is-preview { box-shadow: 0 0 0 2px rgba(255,201,60,.55); }
.crop-box { position: absolute; border: 2px dashed var(--star-yellow); background: rgba(255,201,60,.1); cursor: move; }
.crop-handle { position: absolute; width: 12px; height: 12px; background: var(--star-yellow); border-radius: 2px; }
.crop-handle.nw { left: -6px; top: -6px; cursor: nwse-resize; }
.crop-handle.ne { right: -6px; top: -6px; cursor: nesw-resize; }
.crop-handle.sw { left: -6px; bottom: -6px; cursor: nesw-resize; }
.crop-handle.se { right: -6px; bottom: -6px; cursor: nwse-resize; }
.face-layer { position: absolute; inset: 0; pointer-events: none; border-radius: 12px; overflow: visible; }
.face-box { position: absolute; border: 2px solid #ffd15c; border-radius: 5px; box-sizing: border-box; box-shadow: 0 0 0 1px rgba(30,20,4,.28), inset 0 0 0 1px rgba(255,249,226,.15), 0 0 18px rgba(255,196,52,.18); background: linear-gradient(135deg, rgba(255,213,103,.08), transparent 45%); }
.face-box::before, .face-box::after { content: ''; position: absolute; width: 12px; height: 12px; border: 2px solid #fff2ba; opacity: .95; }
.face-box::before { left: -3px; top: -3px; border-right: none; border-bottom: none; border-radius: 4px 0 0 0; }
.face-box::after { right: -3px; bottom: -3px; border-left: none; border-top: none; border-radius: 0 0 4px 0; }
.face-tag { position: absolute; left: -2px; top: -25px; line-height: 1; padding: 5px 8px 4px; border-radius: 5px 5px 5px 0; background: #332710; color: #fff3c5; font-size: 11px; font-weight: 600; white-space: nowrap; letter-spacing: .02em; box-shadow: 0 3px 8px rgba(0,0,0,.18); }
.face-tag small { margin-left: 3px; color: #ffcf5c; font-weight: 500; }
.detect-caption { display: flex; align-items: center; gap: 7px; color: var(--text-muted); font-size: 12px; letter-spacing: .01em; }
.caption-dot { width: 6px; height: 6px; border-radius: 50%; background: #e0a722; box-shadow: 0 0 0 3px rgba(255,201,60,.20); }
.busy-pill { position: absolute; top: 18px; right: 22px; display: flex; align-items: center; gap: 8px; padding: 8px 13px; border-radius: 999px; background: rgba(53,40,16,.91); color: #fff4d1; font-size: 12px; font-weight: 600; box-shadow: 0 6px 20px rgba(40,25,0,.16); z-index: 10; }
.spinner { width: 12px; height: 12px; border-radius: 50%; border: 2px solid rgba(255,244,209,.28); border-top-color: #ffd15c; animation: spin .8s linear infinite; }
@keyframes spin { to { transform: rotate(360deg); } }
@media (max-width: 1000px) {
  .stage { padding: 20px 18px 38px; }
  .preview-canvas { max-height: calc(100vh - 56px - 112px); }
}
</style>
