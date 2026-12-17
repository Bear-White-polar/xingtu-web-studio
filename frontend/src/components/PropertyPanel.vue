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

      <div class="curve-section">
        <div class="section-title">曲线调整</div>
        <CurveEditor :model-value="curvePoints" @update:model-value="$emit('update-curve-points', $event)" />
      </div>

      <button class="btn-reset" @click="$emit('reset-filters')">重置调色</button>
    </template>

    <!-- 裁剪/旋转 -->
    <template v-else-if="activeTool === 'crop'">
     <button class="btn-reset" @click="$emit('toggle-crop')">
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
      <button class="btn-reset" @click="$emit('add-text')">+ 添加文字</button>
      <div v-for="item in textItems" :key="item.id" class="text-item-card">
        <input class="text-input" v-model="item.content" placeholder="文字内容"
               @change="$emit('push-history', 'text')" />
        <div class="slider-row">
          <label>字号</label>
          <input type="range" min="12" max="96" v-model.number="item.fontSize" />
          <span class="value">{{ item.fontSize }}</span>
        </div>
        <div class="slider-row">
          <label>颜色</label>
          <input type="color" v-model="item.color" />
        </div>
        <div class="row-actions">
          <button class="mini-btn" @click="item.visible = !item.visible">
            {{ item.visible ? '隐藏' : '显示' }}
          </button>
          <button class="mini-btn danger" @click="$emit('remove-text', item.id)">删除</button>
        </div>
      </div>
      <div v-if="!textItems.length" class="hint">点击“添加文字”，再在画布上拖动定位</div>
    </template>

    <!-- 高级 -->
    <template v-else-if="activeTool === 'advanced'">
      <div class="section-title">人脸美颜</div>
      <div class="slider-row">
        <label>磨皮等级</label>
        <input type="range" min="1" max="5" step="1" v-model.number="beauty.smoothLevel" />
        <span class="value">{{ beauty.smoothLevel }}</span>
      </div>
      <button class="adv-btn" :disabled="loading" @click="$emit('run-advanced', 'beauty')">
        {{ activeAdvancedType === 'beauty' ? '取消美颜' : '应用美颜' }}
      </button>

      <div class="section-title">图像增强</div>

      <div class="slider-row">
        <label>去雾强度</label>
        <input type="range" min="0" max="1" step="0.05" v-model.number="advanced.dehazeStrength" />
        <span class="value">{{ advanced.dehazeStrength }}</span>
      </div>
      <button class="adv-btn" :disabled="loading" @click="$emit('run-advanced', 'dehaze')">
        {{ activeAdvancedType === 'dehaze' ? '取消去雾' : '应用去雾' }}
      </button>

      <div class="slider-row">
        <label>锐化强度</label>
        <input type="range" min="0" max="5" step="0.1" v-model.number="advanced.sharpenAmount" />
        <span class="value">{{ advanced.sharpenAmount }}</span>
      </div>
      <button class="adv-btn" :disabled="loading" @click="$emit('run-advanced', 'sharpen')">
        {{ activeAdvancedType === 'sharpen' ? '取消锐化' : '应用锐化' }}
      </button>

      <div class="slider-row">
        <label>平滑等级</label>
        <input type="range" min="1" max="5" step="1" v-model.number="advanced.smoothLevel" />
        <span class="value">{{ advanced.smoothLevel }}</span>
      </div>
      <button class="adv-btn" :disabled="loading" @click="$emit('run-advanced', 'smooth')">
        {{ activeAdvancedType === 'smooth' ? '取消平滑' : '应用平滑' }}
      </button>

      <button class="adv-btn" :disabled="loading" @click="$emit('run-advanced', 'equalize')">
        {{ activeAdvancedType === 'equalize' ? '取消均衡化' : '应用直方图均衡化' }}
      </button>
    </template>

    <div v-else class="placeholder">当前面板：{{ titleMap[activeTool] || activeTool }}</div>
  </aside>
</template>

<script setup>
import CurveEditor from './CurveEditor.vue'

defineProps({
  activeTool: String,
  filters: Object,
  curvePoints: Array,
  transform: Object,
  crop: Object,
  textItems: Array,
  beauty: Object,
  advanced: Object,
  activeAdvancedType: String,
  loading: Boolean,
})
defineEmits([
  'reset-filters', 'push-history', 'run-advanced', 'apply-crop',
  'toggle-crop', 'update-curve-points', 'add-text', 'remove-text',
])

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
.curve-section { margin: 12px 0; }
.section-title { font-size: 13px; color: var(--text-muted); margin-bottom: 6px; }
.text-item-card { border: 1px solid var(--border-color); border-radius: var(--radius-sm); padding: 10px; margin-bottom: 10px; background: #fff; }
.row-actions { display: flex; gap: 8px; }
.mini-btn { flex: 1; padding: 6px; font-size: 12px; border-radius: var(--radius-sm); background: var(--star-yellow-soft); color: var(--text-main); }
.mini-btn.danger { background: #FDE2E2; color: #A33; }
</style>