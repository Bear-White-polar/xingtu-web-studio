<template>
  <main class="stage">
    <input ref="fileInput" type="file" accept="image/*" class="hidden-input" @change="onFileChange" />

    <div v-if="!originalBitmap" class="canvas-placeholder" @click="fileInput.click()"
         @dragover.prevent @drop.prevent="onDrop">
      <span class="big-star">★</span>
      <p>点击或拖拽上传图片，开始星图修图</p>
    </div>

    <div v-else class="canvas-wrapper">
      <canvas ref="canvasRef" class="preview-canvas"></canvas>

      <!-- 文字预览层（真导出时会画进 canvas） -->
      <div v-if="textOverlay.visible"
           class="text-overlay"
           :style="textStyle">{{ textOverlay.content }}</div>

      <!-- 水印预览层 -->
      <div v-if="watermark.visible"
           class="watermark-overlay"
           :class="watermark.position"
           :style="{ opacity: watermark.opacity }">
        {{ watermark.text }}
      </div>
    </div>
  </main>
</template>

<script setup>
import { ref, watch, onMounted, nextTick } from 'vue'
import { applyPixelFilters } from '../utils/pixelFilters'

const props = defineProps({
  originalImageData: Object,
  originalBitmap: Object,
  filters: Object,
  transform: Object,
  textOverlay: Object,
  watermark: Object,
})
const emit = defineEmits(['file-select', 'canvas-ready', 'push-history'])

const fileInput = ref(null)
const canvasRef = ref(null)

function onFileChange(e) {
  const file = e.target.files?.[0]
  if (file) emit('file-select', file)
  e.target.value = ''
}

function onDrop(e) {
  const file = e.dataTransfer.files?.[0]
  if (file && file.type.startsWith('image/')) emit('file-select', file)
}

const textStyle = computed(() => ({
  left: `${props.textOverlay.x}px`,
  top: `${props.textOverlay.y}px`,
  fontSize: `${props.textOverlay.fontSize}px`,
  color: props.textOverlay.color,
}))

import { computed } from 'vue'

// 核心渲染：从原图 ImageData 拷贝后应用像素滤镜
function render() {
  const canvas = canvasRef.value
  const srcData = props.originalImageData
  if (!canvas || !srcData) return

  canvas.width = srcData.width
  canvas.height = srcData.height
  const ctx = canvas.getContext('2d')
  const copy = new ImageData(new Uint8ClampedArray(srcData.data), srcData.width, srcData.height)

  applyPixelFilters(copy, props.filters)
  ctx.putImageData(copy, 0, 0)

  // 旋转预览：若需真旋转用 offscreen canvas 再画回（这里演示 90° 倍数）
  if (props.transform.rotate % 360 !== 0) {
    // 可后续加旋转逻辑
  }
}

watch(
  () => [props.originalImageData, props.filters.brightness, props.filters.contrast,
         props.filters.saturation, props.filters.exposure, props.filters.temperature,
         props.filters.tint, props.transform.rotate],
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
.canvas-wrapper { position: relative; max-width: 100%; max-height: 100%; display: flex; align-items: center; justify-content: center; }
.preview-canvas { max-width: 100%; max-height: calc(100vh - 56px - 48px); border-radius: 8px; box-shadow: 0 8px 24px rgba(0,0,0,.12); }
.text-overlay, .watermark-overlay { position: absolute; pointer-events: none; }
.watermark-overlay.bottom-right { right: 12px; bottom: 12px; }
.watermark-overlay.bottom-left { left: 12px; bottom: 12px; }
.watermark-overlay.top-right { right: 12px; top: 12px; }
.watermark-overlay.top-left { left: 12px; top: 12px; }
</style>