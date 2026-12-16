<template>
  <aside class="panel">
    <h3 class="panel-title">{{ titleMap[activeTool] || '参数面板' }}</h3>

    <!-- 调色 -->
    <template v-if="activeTool === 'adjust'">
      <div class="slider-row" v-for="item in adjustItems" :key="item.key">
        <label>{{ item.label }}</label>
        <input type="range" :min="item.min" :max="item.max" v-model.number="filters[item.key]"
               @change="$emit('push-history', 'adjust')" />
        <span class="value">{{ filters[item.key] }}</span>
      </div>
      <div class="slider-row">
        <label>曲线</label>
        <select v-model="curves.preset" class="text-input" @change="$emit('push-history','curve')">
          <option value="linear">线性</option>
          <option value="bright">提亮</option>
          <option value="dark">压暗</option>
          <option value="s">S 型</option>
          <option value="invert">反相</option>
        </select>
      </div>
      <button class="btn-reset" @click="$emit('reset-filters')">重置调色</button>
    </template>

    <!-- 裁剪/旋转 -->
    <template v-else-if="activeTool === 'crop'">
      <button class="btn-reset" @click="crop.enabled = !crop.enabled">
        {{ crop.enabled ? '取消裁剪框' : '启用裁剪框' }}
      </button>
      <div class="slider-row">
        <label>旋转</label>
        <input type="range" min="0" max="360" step="90" v-model.number="transform.rotate" />
        <span class="value">{{ transform.rotate }}°</span>
      </div>
      <div class="hint">裁剪时可直接拖动虚线框和四角</div>
      <button class="btn-reset" @click="$emit('apply-crop')">应用裁剪</button>
    </template>

    <!-- 文字 -->
    <template v-else-if="activeTool === 'text'">
      <input class="text-input" v-model="textOverlay.content" placeholder="输入文字" />
      <div class="slider-row"><label>字号</label><input type="range" min="12" max="96" v-model.number="textOverlay.fontSize" /></div>
      <div class="slider-row"><label>颜色</label><input type="color" v-model="textOverlay.color" /></div>
      <button class="btn-reset" @click="textOverlay.visible = !textOverlay.visible">
        {{ textOverlay.visible ? '隐藏文字' : '显示文字' }}
      </button>
      <div class="hint">显示后可在画布上直接拖动文字</div>
    </template>

    <!-- 水印 -->
    <template v-else-if="activeTool === 'watermark'">
      <input class="text-input" v-model="watermark.text" placeholder="水印文字" />
      <div class="slider-row"><label>透明度</label><input type="range" min="0.1" max="1" step="0.05" v-model.number="watermark.opacity" /></div>
      <select v-model="watermark.position" class="text-input">
        <option value="bottom-right">右下角</option>
        <option value="bottom-left">左下角</option>
        <option value="top-right">右上角</option>
        <option value="top-left">左上角</option>
      </select>
      <button class="btn-reset" @click="watermark.visible = !watermark.visible">
        {{ watermark.visible ? '隐藏水印' : '显示水印' }}
      </button>
    </template>

    <!-- 高级 -->
    <template v-else-if="activeTool === 'advanced'">
      <button class="adv-btn" @click="$emit('run-advanced', 'equalize')">直方图均衡化</button>
      <button class="adv-btn" @click="$emit('run-advanced', 'sharpen')">锐化</button>
      <button class="adv-btn" @click="$emit('run-advanced', 'smooth')">平滑</button>
      <button class="adv-btn" @click="$emit('run-advanced', 'dehaze')">去雾</button>
      <button class="adv-btn" @click="$emit('run-advanced', 'beauty')">人脸美颜</button>
    </template>

    <div v-else class="placeholder">当前面板：{{ titleMap[activeTool] || activeTool }}</div>
  </aside>
</template>

<script setup>
defineProps({
  activeTool: String,
  filters: Object,
  curves: Object,
  transform: Object,
  crop: Object,
  textOverlay: Object,
  watermark: Object,
})
defineEmits(['reset-filters', 'push-history', 'run-advanced', 'apply-crop'])

const titleMap = {
  upload: '上传图片', adjust: '基础调整', crop: '裁剪旋转',
  text: '文字', watermark: '水印', advanced: '高级功能',
}
const adjustItems = [
  { key: 'brightness', label: '亮度', min: -100, max: 100 },
  { key: 'contrast', label: '对比度', min: -100, max: 100 },
  { key: 'saturation', label: '饱和度', min: -100, max: 100 },
  { key: 'exposure', label: '曝光', min: -100, max: 100 },
  { key: 'lightness', label: '光感', min: -100, max: 100 },
  { key: 'temperature', label: '色温', min: -100, max: 100 },
  { key: 'tint', label: '色调', min: -100, max: 100 },
  { key: 'hue', label: '色相 H', min: -180, max: 180 },
  { key: 'hslSat', label: 'HSL 饱和 S', min: -100, max: 100 },
  { key: 'hslLight', label: 'HSL 亮度 L', min: -100, max: 100 },
]
</script>

<style scoped>
.panel { width: 300px; background: var(--bg-panel); border-left: 1px solid var(--border-color); padding: 16px; overflow-y: auto; }
.panel-title { font-size: 15px; margin-bottom: 12px; }
.slider-row { display: flex; align-items: center; gap: 8px; margin-bottom: 10px; font-size: 13px; }
.slider-row label { width: 68px; color: var(--text-muted); }
.slider-row input[type=range] { flex: 1; accent-color: var(--star-yellow); }
.value { width: 36px; text-align: right; font-size: 12px; color: var(--text-muted); }
.btn-reset, .adv-btn { width: 100%; padding: 8px; margin-top: 8px; border-radius: var(--radius-sm); background: var(--star-yellow-soft); color: var(--text-main); font-weight: 600; }
.text-input { width: 100%; padding: 8px; margin-bottom: 8px; border: 1px solid var(--border-color); border-radius: var(--radius-sm); background: #fff; color: var(--text-main); }
.hint { font-size: 12px; color: var(--text-muted); margin: 8px 0; }
.placeholder { font-size: 13px; color: var(--text-muted); }
</style>