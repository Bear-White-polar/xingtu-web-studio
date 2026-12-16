<template>
  <div class="curve-editor">
    <canvas ref="canvasRef" width="240" height="240"
            @pointerdown="onDown" @pointermove="onMove" @pointerup="onUp" />
    <div class="curve-actions">
      <button class="btn-reset" @click="reset">重置曲线</button>
    </div>
  </div>
</template>

<script setup>
import { ref, onMounted, watch } from 'vue'

const props = defineProps({
  modelValue: { type: Array, default: () => [{ x: 0, y: 0 }, { x: 1, y: 1 }] },
})
const emit = defineEmits(['update:modelValue'])

const canvasRef = ref(null)
let draggingIndex = -1
const pad = 10
const size = 240
const plot = size - pad * 2

function toCanvas(p) {
  return {
    x: pad + p.x * plot,
    y: pad + (1 - p.y) * plot,
  }
}
function fromCanvas(cx, cy) {
  return {
    x: Math.max(0, Math.min(1, (cx - pad) / plot)),
    y: Math.max(0, Math.min(1, 1 - (cy - pad) / plot)),
  }
}

function draw() {
  const canvas = canvasRef.value
  if (!canvas) return
  const ctx = canvas.getContext('2d')
  ctx.clearRect(0, 0, size, size)

  // 背景网格
  ctx.strokeStyle = '#F0E2B6'
  ctx.lineWidth = 1
  for (let i = 0; i <= 4; i++) {
    const v = pad + (plot * i) / 4
    ctx.beginPath(); ctx.moveTo(v, pad); ctx.lineTo(v, pad + plot); ctx.stroke()
    ctx.beginPath(); ctx.moveTo(pad, v); ctx.lineTo(pad + plot, v); ctx.stroke()
  }

  // 对角线
  ctx.strokeStyle = '#D8C68A'
  ctx.beginPath()
  ctx.moveTo(pad, pad + plot)
  ctx.lineTo(pad + plot, pad)
  ctx.stroke()

  // 曲线
  const pts = [...props.modelValue].sort((a, b) => a.x - b.x)
  ctx.strokeStyle = '#FFC93C'
  ctx.lineWidth = 2
  ctx.beginPath()
  pts.forEach((p, i) => {
    const c = toCanvas(p)
    if (i === 0) ctx.moveTo(c.x, c.y)
    else ctx.lineTo(c.x, c.y)
  })
  ctx.stroke()

  // 控制点
  pts.forEach((p, i) => {
    const c = toCanvas(p)
    ctx.fillStyle = i === draggingIndex ? '#FF8A00' : '#FFC93C'
    ctx.beginPath()
    ctx.arc(c.x, c.y, 6, 0, Math.PI * 2)
    ctx.fill()
    ctx.strokeStyle = '#4A3F2A'
    ctx.lineWidth = 1
    ctx.stroke()
  })
}

function onDown(e) {
  const rect = canvasRef.value.getBoundingClientRect()
  const cx = e.clientX - rect.left
  const cy = e.clientY - rect.top
  const pts = props.modelValue
  let found = -1
  for (let i = 0; i < pts.length; i++) {
    const c = toCanvas(pts[i])
    if (Math.hypot(c.x - cx, c.y - cy) < 12) { found = i; break }
  }
  if (found === -1) {
    // 点击空白处添加控制点
    const p = fromCanvas(cx, cy)
    const newPts = [...pts, p].sort((a, b) => a.x - b.x)
    emit('update:modelValue', newPts)
    found = newPts.findIndex(q => q.x === p.x && q.y === p.y)
  }
  draggingIndex = found
  canvasRef.value.setPointerCapture(e.pointerId)
  draw()
}

function onMove(e) {
  if (draggingIndex === -1) return
  const rect = canvasRef.value.getBoundingClientRect()
  const p = fromCanvas(e.clientX - rect.left, e.clientY - rect.top)
  const pts = [...props.modelValue]
  // 起点/终点只允许上下移动，锁定 x
  if (draggingIndex === 0) { pts[draggingIndex] = { x: 0, y: p.y } }
  else if (draggingIndex === pts.length - 1) { pts[draggingIndex] = { x: 1, y: p.y } }
  else { pts[draggingIndex] = p }
  emit('update:modelValue', pts)
  draw()
}

function onUp(e) {
  draggingIndex = -1
  draw()
}

function reset() {
  emit('update:modelValue', [{ x: 0, y: 0 }, { x: 1, y: 1 }])
}

watch(() => props.modelValue, draw, { deep: true })
onMounted(draw)
</script>

<style scoped>
.curve-editor { margin: 8px 0; }
canvas { border: 1px solid var(--border-color); border-radius: 8px; background: #fff; touch-action: none; }
.curve-actions { display: flex; justify-content: flex-end; margin-top: 6px; }
</style>