<template>
  <aside class="panel">
    <div class="panel-heading">
      <span class="eyebrow">EDIT PARAMETERS</span>
      <h3 class="panel-title">{{ titleMap[activeTool] || '参数面板' }}</h3>
    </div>

    <!-- 调色 -->
    <section v-if="activeTool === 'adjust'" class="card">
      <div class="slider-row" v-for="item in adjustItems" :key="item.key">
        <label :for="`filter-${item.key}`">{{ item.label }}</label>
        <input :id="`filter-${item.key}`" type="range" :min="item.min" :max="item.max" :step="item.step"
               v-model.number="filters[item.key]" @change="$emit('push-history', '基础调色')" />
        <output class="value">{{ formatAdjustValue(filters[item.key]) }}</output>
      </div>

      <div class="curve-section">
        <div class="section-caption">曲线调整</div>
        <CurveEditor :model-value="curvePoints" @update:model-value="$emit('update-curve-points', $event)" />
      </div>

      <button class="btn-wide" @click="$emit('reset-filters')">重置调色与旋转</button>
      <p class="hint">拖动滑块调整明暗与色彩，点击画布外可结束本次调整。</p>
    </section>

    <!-- 裁剪/旋转 -->
    <section v-else-if="activeTool === 'crop'" class="card">
      <button class="btn-wide primary" @click="$emit('toggle-crop')">
        {{ crop.enabled ? '取消裁剪框' : '启用裁剪框' }}
      </button>
      <div class="slider-row spaced">
        <label for="rotate-slider">旋转</label>
        <input id="rotate-slider" type="range" min="0" max="360" step="90" v-model.number="transform.rotate" />
        <output class="value">{{ transform.rotate }}°</output>
      </div>
      <p class="hint">拖动边框或四角选择保留区域，确认后点击“应用裁剪 / 旋转”。</p>
      <button class="btn-wide" @click="$emit('apply-crop')">应用裁剪 / 旋转</button>
    </section>

    <!-- 文字 -->
    <template v-else-if="activeTool === 'text'">
      <button class="btn-wide primary" @click="$emit('add-text')">＋ 添加文字</button>
      <div v-for="item in textItems" :key="item.id" class="text-item-card">
        <input class="text-input" v-model="item.content" placeholder="文字内容"
               @change="$emit('push-history', '文字内容')" />
        <div class="slider-row">
          <label>字号</label>
          <input type="range" min="12" max="96" v-model.number="item.fontSize" @change="$emit('push-history', '文字字号')" />
          <output class="value">{{ item.fontSize }}</output>
        </div>
        <div class="slider-row">
          <label>颜色</label>
          <input type="color" v-model="item.color" @change="$emit('push-history', '文字颜色')" />
        </div>
        <div class="row-actions">
          <button class="mini-btn" @click="item.visible = !item.visible; $emit('push-history', '显示或隐藏文字')">
            {{ item.visible ? '隐藏' : '显示' }}
          </button>
          <button class="mini-btn danger" @click="$emit('remove-text', item.id)">删除</button>
        </div>
      </div>
      <p v-if="!textItems.length" class="empty-tip">还没有文字。点击“添加文字”后，可直接在画布上拖动定位。</p>
    </template>

    <!-- 水印 -->
    <template v-else-if="activeTool === 'watermark'">
      <section class="card">
        <label class="field-label" for="watermark-brand">主水印内容</label>
        <input id="watermark-brand" class="text-input" data-testid="watermark-brand" v-model="watermark.brandText"
               maxlength="48" placeholder="醒图工坊" @change="$emit('push-history', '修改水印内容')" />
        <p class="field-note">可直接修改水印文字。</p>

        <div class="slider-row spaced">
          <label for="watermark-opacity">不透明度</label>
          <input id="watermark-opacity" data-testid="watermark-opacity" type="range" min="30" max="100" step="1"
                 v-model.number="watermark.opacity" @change="$emit('push-history', '修改水印透明度')" />
          <output class="value">{{ watermark.opacity }}%</output>
        </div>

        <label class="check-row">
          <input v-model="watermark.showDate" data-testid="watermark-show-date" type="checkbox"
                 @change="$emit('push-history', '切换生成日期')" />
          <span><strong>添加生成日期</strong><small>在主文字下方显示年月日</small></span>
        </label>
        <input v-if="watermark.showDate" class="text-input compact" data-testid="watermark-date" type="date"
               v-model="watermark.date" aria-label="水印生成日期" @change="$emit('push-history', '修改水印生成日期')" />

        <label class="check-row">
          <input v-model="watermark.showCapture" data-testid="watermark-show-capture" type="checkbox"
                 @change="$emit('push-history', '切换拍摄信息')" />
          <span><strong>添加拍摄时间与地点</strong><small>手动填写拍摄信息</small></span>
        </label>
        <div v-if="watermark.showCapture" class="stack">
          <input class="text-input compact" data-testid="watermark-captured-at" type="datetime-local"
                 v-model="watermark.capturedAt" aria-label="照片拍摄时间"
                 @change="$emit('push-history', '修改拍摄时间')" />
          <input class="text-input compact" data-testid="watermark-location" v-model="watermark.location"
                 maxlength="32" placeholder="拍摄地点，例如：杭州 · 西湖" aria-label="照片拍摄地点"
                 @change="$emit('push-history', '修改拍摄地点')" />
        </div>

        <div class="button-row">
          <button class="btn-primary" data-testid="generate-watermark" :disabled="loading" @click="$emit('generate-watermark')">
            {{ watermarkPreviewActive ? '重新生成预览' : '生成水印' }}
          </button>
          <button v-if="watermarkPreviewActive" class="btn-ghost" data-testid="cancel-watermark"
                  :disabled="loading" @click="$emit('cancel-watermark')">取消预览</button>
        </div>
        <button class="btn-wide export-watermark" data-testid="export-watermark" :disabled="loading" @click="$emit('export-watermark')">
          单独导出带水印图片
        </button>
        <p v-if="watermarkPreviewActive" class="success-note">预览已生成，调整不透明度可实时查看。</p>
        <p class="hint">修改内容或选项后预览会自动更新；取消预览可返回原图。</p>
      </section>
    </template>

    <!-- 人脸美颜 -->
    <template v-else-if="activeTool === 'advanced'">
      <section class="card beauty-card">
        <div class="workflow-state" :class="`state-${status.className}`">
          <span class="state-dot" />
          <div>
            <strong>{{ status.title }}</strong>
            <small>{{ status.hint }}</small>
          </div>
        </div>

        <div v-if="faces.length" class="face-targets" role="group" aria-label="选择要美颜的人脸">
          <button class="face-target" :class="{ active: beautyTarget === 'all' }" data-testid="beauty-target-all"
                  @click="$emit('select-beauty-target', 'all')">
            全部人脸 <small>{{ faces.length }}</small>
          </button>
          <button v-for="(face, index) in faces" :key="face.id" class="face-target"
                  :class="{ active: beautyTarget === face.id }" :data-testid="`beauty-target-${face.id}`"
                  @click="$emit('select-beauty-target', face.id)">
            人脸 {{ index + 1 }} <small>#{{ face.id }}</small>
          </button>
        </div>
        <div v-if="faces.length" class="target-hint-row">
          <span>{{ targetHint }}</span>
          <button v-if="beautyTarget !== 'all'" class="copy-face-btn" data-testid="copy-beauty-to-all"
                  @click="$emit('copy-beauty-to-all')">复制到全部人脸</button>
        </div>

        <div class="workflow-grid">
          <button class="work-btn detect" data-testid="detect-faces" :disabled="loading || beautyPreviewing" @click="$emit('detect-faces')">
            {{ loading && detection.count === 0 && !beautyPreviewing ? '检测中…' : '检测人脸' }}
          </button>
          <button class="work-btn preview" data-testid="preview-beauty"
                  :disabled="loading || beautyPreviewing || detection.status !== 'done' || detection.count < 1"
                  @click="$emit('preview-beauty')">预览人脸美颜</button>
          <button class="work-btn cancel" data-testid="cancel-beauty" :disabled="!beautyPreviewing" @click="$emit('cancel-beauty')">取消预览</button>
          <button class="work-btn apply" data-testid="apply-beauty" :disabled="!beautyPreviewing || loading" @click="$emit('apply-beauty')">应用人脸美颜</button>
        </div>
        <div class="workflow-foot">
          <button class="link-btn" data-testid="undo-beauty" :disabled="!canUndo || loading" @click="$emit('undo-beauty')">↶ 撤销美颜（回到上一步）</button>
          <button class="link-btn" data-testid="reset-beauty" :disabled="beautyBusy" @click="$emit('reset-beauty')">参数归零</button>
        </div>
        <p class="hint">选择调整对象并拖动滑块即可实时预览，确认后点击“应用人脸美颜”。</p>
      </section>

      <section v-for="group in beautyGroups" :key="group.key" class="card">
        <div class="section-heading">
          <h4>{{ group.label }}</h4>
          <span class="range-note">{{ group.key === 'skin' ? '0～100' : '−100～100 / 0～100' }}</span>
        </div>
        <p class="section-desc">{{ group.description }}</p>
        <div v-for="field in fieldsByGroup[group.key]" :key="field.key" class="slider-row beauty-row" :title="field.hint">
          <label :for="`beauty-${field.key}`">{{ field.label }}</label>
          <input :id="`beauty-${field.key}`" :data-testid="`beauty-${field.key}`" type="range"
                 :min="field.min" :max="field.max" :step="1"
                 v-model.number="beauty[field.key]" :aria-label="field.label"
                 @pointerdown="$emit('beauty-interaction-start')"
                 @keydown="$emit('beauty-interaction-start')"
                 @input="$emit('beauty-param-input', field.key)" />
          <output class="value" :class="{ positive: field.signed && beauty[field.key] > 0, negative: beauty[field.key] < 0 }">
            {{ formatBeautyValue(field, beauty[field.key]) }}
          </output>
        </div>
        <p v-if="group.key === 'features'" class="hint">悬停滑块可查看各项作用说明。</p>
      </section>

      <section v-if="beautyRecords.length" class="card records-card">
        <div class="section-heading">
          <h4>美颜记录</h4>
          <span class="range-note">{{ beautyRecords.length }} 条已应用</span>
        </div>
        <ol class="record-list">
          <li v-for="record in beautyRecords" :key="record.id">
            <span class="record-index">{{ record.index }}</span>
            <div>
              <strong>{{ record.label }}</strong>
              <p>{{ record.summary }}</p>
            </div>
          </li>
        </ol>
        <p class="hint">可在顶部“撤销”或“重做”调整记录。</p>
      </section>
    </template>

    <!-- 独立图像增强工具 -->
    <template v-else-if="activeTool === 'enhance'">
      <section class="card enhancement-card">
        <div class="workflow-state" :class="`state-${enhancePreviewing ? 'previewing' : 'idle'}`">
          <span class="state-dot" />
          <div>
            <strong>{{ enhanceStatusTitle }}</strong>
            <small>{{ enhanceStatusHint }}</small>
          </div>
        </div>

        <div class="effect-block">
          <div class="slider-row">
            <label for="dehaze-slider">去雾强度</label>
            <input id="dehaze-slider" data-testid="enhance-dehaze" type="range" min="0" max="100" step="1"
                   v-model.number="advanced.dehazeStrength" @input="$emit('enhance-param-input', 'dehaze')" />
            <output class="value">{{ advanced.dehazeStrength }}%</output>
          </div>
          <button class="effect-btn" :class="{ active: enhanceConfig.dehazeOn }" :disabled="loading" data-testid="enhance-toggle-dehaze"
                  @click="$emit('toggle-enhance', 'dehaze')">{{ effectButtonLabel('dehaze', '去雾') }}</button>
        </div>

        <div class="effect-block">
          <div class="slider-row">
            <label for="sharpen-slider">锐化强度</label>
            <input id="sharpen-slider" data-testid="enhance-sharpen" type="range" min="0" max="20" step="0.1"
                   v-model.number="advanced.sharpenAmount" @input="$emit('enhance-param-input', 'sharpen')" />
            <output class="value">{{ advanced.sharpenAmount }}</output>
          </div>
          <button class="effect-btn" :class="{ active: enhanceConfig.sharpenOn }" :disabled="loading" data-testid="enhance-toggle-sharpen"
                  @click="$emit('toggle-enhance', 'sharpen')">{{ effectButtonLabel('sharpen', '锐化') }}</button>
        </div>

        <div class="effect-block">
          <div class="slider-row">
            <label for="smooth-slider">平滑强度</label>
            <input id="smooth-slider" data-testid="enhance-smooth" type="range" min="1" max="5" step="1"
                   v-model.number="advanced.smoothLevel" @input="$emit('enhance-param-input', 'smooth')" />
            <output class="value">{{ advanced.smoothLevel }}</output>
          </div>
          <button class="effect-btn" :class="{ active: enhanceConfig.smoothOn }" :disabled="loading" data-testid="enhance-toggle-smooth"
                  @click="$emit('toggle-enhance', 'smooth')">{{ effectButtonLabel('smooth', '平滑') }}</button>
        </div>

        <div v-if="enhancePreviewing" class="button-row enhance-actions">
          <button class="btn-primary" data-testid="apply-enhance" :disabled="loading" @click="$emit('commit-enhance')">应用当前增强</button>
          <button class="btn-ghost" data-testid="cancel-enhance" @click="$emit('cancel-enhance')">取消预览</button>
        </div>

        <div class="effect-block equalize-block">
          <button class="effect-btn" :class="{ active: enhanceConfig.equalizeOn }" :disabled="loading"
                  data-testid="enhance-toggle-equalize" @click="$emit('toggle-enhance', 'equalize')">
            {{ effectButtonLabel('equalize', '直方图均衡化') }}
          </button>
        </div>
      </section>
      <section class="card">
        <h4 class="compact-title">效果说明</h4>
        <ul class="effect-help">
          <li><strong>去雾</strong>：数值越高，雾感去除越强。</li>
          <li><strong>锐化</strong>：数值越高，轮廓与细节越清晰。</li>
          <li><strong>平滑</strong>：1–5 级，数值越高，纹理越柔和。</li>
          <li><strong>直方图均衡化</strong>：一键拉开明暗层次。</li>
        </ul>
      </section>
    </template>

    <section v-else class="card empty-card">
      <p>点击画布或右上角“打开图片”导入一张照片。</p>
      <small>导入后可在左侧选择调色、构图、文字、水印、美颜或增强。</small>
    </section>
  </aside>
</template>

<script setup>
import { computed } from 'vue'
import CurveEditor from './CurveEditor.vue'
import { BEAUTY_FIELDS, BEAUTY_GROUPS } from '../utils/beautyParams'

const props = defineProps({
  activeTool: String,
  filters: Object,
  curvePoints: Array,
  transform: Object,
  crop: Object,
  textItems: Array,
  beauty: Object,
  beautyTarget: { type: [String, Number], default: 'all' },
  advanced: Object,
  watermark: Object,
  detection: Object,
  faces: Array,
  beautyPreviewing: Boolean,
  beautyBusy: Boolean,
  enhancePreviewing: Boolean,
  enhanceConfig: { type: Object, default: () => ({ dehazeOn: false, equalizeOn: false, sharpenOn: false, smoothOn: false }) },
  watermarkPreviewActive: Boolean,
  canUndo: Boolean,
  beautyRecords: Array,
  loading: Boolean,
})
defineEmits([
  'reset-filters', 'push-history', 'apply-crop', 'toggle-crop',
  'update-curve-points', 'add-text', 'remove-text', 'detect-faces', 'preview-beauty',
  'cancel-beauty', 'apply-beauty', 'undo-beauty', 'reset-beauty', 'generate-watermark',
  'cancel-watermark', 'export-watermark', 'beauty-param-input', 'beauty-interaction-start',
  'select-beauty-target', 'copy-beauty-to-all',
  'enhance-param-input', 'toggle-enhance', 'commit-enhance', 'cancel-enhance',
])

const titleMap = {
  upload: '上传图片', adjust: '基础调整', crop: '裁剪旋转', text: '文字叠加',
  watermark: '水印', advanced: '人脸美颜', enhance: '图像增强',
}
const adjustItems = [
  { key: 'brightness', label: '亮度', min: -200, max: 200, step: 1 },
  { key: 'contrast', label: '对比度', min: -100, max: 200, step: 1 },
  { key: 'saturation', label: '饱和度', min: -100, max: 200, step: 1 },
  { key: 'exposure', label: '曝光', min: -200, max: 200, step: 1 },
  { key: 'lightness', label: '光感', min: -200, max: 200, step: 1 },
  { key: 'temperature', label: '色温', min: -200, max: 200, step: 1 },
  { key: 'tint', label: '色调', min: -200, max: 200, step: 1 },
  { key: 'hue', label: '色相 H', min: -180, max: 180, step: 1 },
  { key: 'hslSat', label: 'HSL 饱和 S', min: -100, max: 200, step: 1 },
  { key: 'hslLight', label: 'HSL 亮度 L', min: -100, max: 100, step: 1 },
]
const beautyGroups = BEAUTY_GROUPS
const fieldsByGroup = Object.fromEntries(
  BEAUTY_GROUPS.map(group => [group.key, BEAUTY_FIELDS.filter(field => field.group === group.key)]),
)

const status = computed(() => {
  const count = Number(props.detection?.count || 0)
  if (props.beautyPreviewing) {
    return {
      className: 'previewing',
      title: props.beautyBusy ? '正在更新预览…' : '美颜预览中',
      hint: '确认后点击“应用人脸美颜”。',
    }
  }
  if (props.detection?.status === 'done' && count > 0) {
    return {
      className: 'detected',
      title: `已定位 ${count} 张人脸`,
      hint: '可开始调整，或选择单个人脸分别设置。',
    }
  }
  if (props.detection?.status === 'done') {
    return {
      className: 'warning',
      title: '没有检测到可用人脸',
      hint: '请换一张正面、清晰、光线均匀且遮挡更少的照片再试。',
    }
  }
  return {
    className: 'idle',
    title: '等待检测人脸',
    hint: '点击“检测人脸”，或直接拖动滑块自动识别。',
  }
})

const targetHint = computed(() => {
  if (props.beautyTarget === 'all') return '调整将同步到全部人脸；点击单个人脸可分别设置。'
  const index = (props.faces || []).findIndex(face => face.id === props.beautyTarget)
  return `只调整人脸 ${index + 1}，其他人脸保持不变。`
})

const enhanceLabels = { dehaze: '去雾', equalize: '直方图均衡化', sharpen: '锐化', smooth: '平滑' }
const activeEnhanceNames = computed(() => {
  const names = []
  if (props.enhanceConfig?.dehazeOn) names.push(enhanceLabels.dehaze)
  if (props.enhanceConfig?.equalizeOn) names.push(enhanceLabels.equalize)
  if (props.enhanceConfig?.smoothOn) names.push(enhanceLabels.smooth)
  if (props.enhanceConfig?.sharpenOn) names.push(enhanceLabels.sharpen)
  return names
})
const enhanceStatusTitle = computed(() => {
  if (props.enhancePreviewing) return props.loading ? '正在更新预览…' : `正在预览：${activeEnhanceNames.value.join(' + ') || '原图'}`
  if (activeEnhanceNames.value.length) return `已应用：${activeEnhanceNames.value.join(' + ')}`
  return '调整数值查看效果'
})
const enhanceStatusHint = computed(() => {
  if (props.enhancePreviewing) return '点击“应用当前增强”保存；取消可恢复。'
  if (activeEnhanceNames.value.length) return '可继续调整数值，或添加另一种增强。'
  return '拖动滑块或点击按钮添加效果并预览。'
})

function effectButtonLabel(type, label) {
  return props.enhanceConfig?.[`${type}On`] ? `移除${label}` : `添加${label}`
}

function formatAdjustValue(value) {
  return Number.isInteger(value) ? value : Number(value).toFixed(1)
}

function formatBeautyValue(field, value) {
  const numeric = Number(value || 0)
  if (field.signed && numeric > 0) return `+${numeric}`
  return numeric
}
</script>

<style scoped>
.panel { width: 376px; flex: 0 0 376px; background: var(--bg-panel); border-left: 1px solid var(--border-color); padding: 20px 18px 32px; overflow-y: auto; scrollbar-width: thin; scrollbar-color: #e5d3a1 transparent; }
.panel-heading { padding: 2px 4px 14px; }
.eyebrow { display: block; font-size: 9px; font-weight: 800; letter-spacing: .18em; color: #b08d4e; line-height: 1.3; }
.panel-title { font-size: 19px; margin-top: 4px; letter-spacing: .02em; color: #3e301b; }
.card { background: #fffefa; border: 1px solid var(--border-color); border-radius: 14px; padding: 15px 14px; margin-bottom: 12px; box-shadow: 0 4px 16px rgba(109,76,16,.035); }
.card h4 { font-size: 14px; color: #3e301b; letter-spacing: .01em; }
.card-title-row, .section-heading { display: flex; align-items: center; justify-content: space-between; gap: 10px; margin-bottom: 10px; }
.section-heading { margin-bottom: 5px; }
.small-badge, .range-note { padding: 3px 7px; border-radius: 6px; background: #f9f0d8; color: #91703a; font-size: 10px; white-space: nowrap; font-weight: 600; }
.section-desc { font-size: 11px; color: #97825f; line-height: 1.65; margin: 2px 0 11px; }
.slider-row { display: flex; align-items: center; gap: 9px; margin-bottom: 11px; font-size: 13px; min-height: 25px; }
.slider-row.spaced { margin-top: 15px; }
.slider-row label { width: 76px; flex: 0 0 76px; color: #6f5b3c; white-space: nowrap; }
.slider-row input[type=range] { flex: 1; min-width: 0; height: 4px; accent-color: #dba322; cursor: pointer; }
.slider-row input[type=color] { flex: 1; height: 28px; border: 1px solid var(--border-color); border-radius: 6px; background: #fff; }
.value { width: 44px; flex: 0 0 44px; text-align: right; font-size: 12px; color: #796444; font-variant-numeric: tabular-nums; font-weight: 600; }
.value.positive { color: #a5680d; }
.value.negative { color: #657c9a; }
.hint { font-size: 11px; line-height: 1.68; color: #9b8867; margin-top: 10px; }
.btn-wide, .btn-primary, .btn-ghost, .effect-btn { width: 100%; padding: 9px 11px; border-radius: 9px; font-weight: 650; font-size: 12px; transition: background .15s, transform .15s, box-shadow .15s; }
.btn-wide, .effect-btn { background: #fff1c5; color: #5e430f; }
.btn-wide:hover:not(:disabled), .effect-btn:hover:not(:disabled) { background: #ffe8a6; }
.btn-primary { background: linear-gradient(135deg, #ffd15c, #f4b72e); color: #3d2b07; box-shadow: 0 4px 12px rgba(218,154,22,.17); }
.btn-primary:hover:not(:disabled) { box-shadow: 0 6px 15px rgba(218,154,22,.26); transform: translateY(-1px); }
.btn-ghost { background: #f7f0df; color: #806a47; }
.btn-wide:disabled, .btn-primary:disabled, .btn-ghost:disabled, .effect-btn:disabled { opacity: .44; cursor: not-allowed; }
.text-input { width: 100%; padding: 9px 10px; border: 1px solid #ead9b1; border-radius: 8px; background: #fff; color: #49391f; font-size: 12px; outline: none; }
.text-input:focus { border-color: #e4b241; box-shadow: 0 0 0 3px rgba(245,191,61,.13); }
.text-input.compact { margin: 2px 0 10px; }
.field-label { display: block; margin-bottom: 6px; font-size: 12px; color: #6f5b3c; font-weight: 600; }
.field-note { margin: 6px 0 2px; font-size: 10px; color: #a18e6c; line-height: 1.55; }
.check-row { display: flex; align-items: flex-start; gap: 8px; margin-top: 13px; font-size: 12px; cursor: pointer; }
.check-row input { margin-top: 3px; accent-color: #dba322; }
.check-row span { display: flex; flex-direction: column; gap: 2px; }
.check-row strong { font-size: 12px; color: #5e4b2f; font-weight: 600; }
.check-row small { font-size: 10px; color: #a18e6c; line-height: 1.4; }
.button-row { display: flex; gap: 8px; margin-top: 15px; }
.button-row .btn-primary { flex: 1; }
.button-row .btn-ghost { width: auto; padding-left: 14px; padding-right: 14px; }
.export-watermark { margin-top: 8px; background: #f5ead1; }
.success-note { margin-top: 10px; padding: 8px 9px; border-radius: 7px; background: #edf7ee; color: #477251; font-size: 11px; line-height: 1.55; }
.explanation-card { background: #fcf8ed; box-shadow: none; }
.explanation-card h4 { margin-bottom: 9px; }
.explanation-card ul { padding-left: 16px; display: flex; flex-direction: column; gap: 8px; }
.explanation-card li { color: #84704e; font-size: 11px; line-height: 1.7; }
.explanation-card li strong { color: #5e4b2f; font-weight: 650; }
.curve-section { margin: 15px 0 10px; }
.section-caption { font-size: 12px; color: #756142; font-weight: 600; margin-bottom: 5px; }
.empty-tip { margin-top: 12px; font-size: 12px; color: #96815f; line-height: 1.75; }
.empty-card { color: #8b7654; font-size: 13px; line-height: 1.9; }
.empty-card small { font-size: 11px; color: #a18e6c; }
.text-item-card { border: 1px solid var(--border-color); border-radius: 10px; padding: 11px; margin: 11px 0; background: #fff; }
.row-actions { display: flex; gap: 8px; }
.mini-btn { flex: 1; padding: 6px; font-size: 11px; border-radius: 7px; background: #fff0c5; color: #654b1c; }
.mini-btn.danger { background: #fde8e4; color: #a04a3a; }
.beauty-card { background: linear-gradient(155deg, #fffdf5 0%, #fff8e8 100%); border-color: #ecd8a8; }
.workflow-state { display: flex; align-items: flex-start; gap: 9px; padding: 10px; border-radius: 9px; background: #faf3e2; margin-bottom: 11px; }
.state-dot { flex: 0 0 auto; width: 8px; height: 8px; border-radius: 50%; margin-top: 5px; background: #bea980; box-shadow: 0 0 0 4px rgba(190,169,128,.14); }
.state-detected { background: #eff7eb; }
.state-detected .state-dot { background: #5b9a60; box-shadow: 0 0 0 4px rgba(91,154,96,.14); }
.state-previewing { background: #fff2d1; }
.state-previewing .state-dot { background: #de9916; box-shadow: 0 0 0 4px rgba(222,153,22,.16); }
.state-warning .state-dot { background: #cf7059; box-shadow: 0 0 0 4px rgba(207,112,89,.13); }
.workflow-state strong { display: block; font-size: 12px; color: #514021; line-height: 1.4; }
.workflow-state small { display: block; margin-top: 3px; color: #8e7b5b; font-size: 10px; line-height: 1.55; }
.face-targets { display: flex; flex-wrap: wrap; gap: 5px; margin-bottom: 7px; }
.face-target { padding: 6px 9px; border-radius: 8px; border: 1px solid #ead8b2; background: #fffdf8; color: #806941; font-size: 11px; font-weight: 600; transition: background .15s, border-color .15s, color .15s; }
.face-target small { margin-left: 2px; font-size: 9px; font-weight: 500; color: #ae9668; }
.face-target:hover { background: #fff3d1; }
.face-target.active { background: #3f3019; border-color: #3f3019; color: #fff2c9; box-shadow: 0 3px 9px rgba(54,37,11,.14); }
.face-target.active small { color: #efcb74; }
.target-hint-row { display: flex; align-items: center; justify-content: space-between; gap: 8px; margin: 0 0 10px; padding: 7px 8px; border-radius: 7px; background: #fbf2dc; color: #7e6843; font-size: 10px; line-height: 1.55; }
.copy-face-btn { flex: 0 0 auto; padding: 4px 6px; border-radius: 6px; background: #fffdf8; border: 1px solid #ead6aa; color: #876323; font-size: 10px; font-weight: 650; }
.copy-face-btn:hover { background: #fff0c7; }
.workflow-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 7px; }
.work-btn { padding: 9px 4px; border-radius: 8px; font-weight: 650; font-size: 12px; border: 1px solid transparent; transition: filter .15s, transform .15s; }
.work-btn:hover:not(:disabled) { filter: brightness(.975); transform: translateY(-1px); }
.work-btn:disabled { opacity: .39; cursor: not-allowed; }
.work-btn.detect { background: #f1ead9; color: #655233; border-color: #e8dabd; }
.work-btn.preview { background: #fff0c5; color: #654a14; border-color: #f2d993; }
.work-btn.cancel { background: #fffdf9; color: #856e4e; border-color: #e9dcc0; }
.work-btn.apply { background: linear-gradient(135deg, #4b3a20, #332613); color: #fff2c8; box-shadow: 0 4px 10px rgba(51,38,19,.15); }
.workflow-foot { display: flex; align-items: center; justify-content: space-between; gap: 8px; margin-top: 9px; }
.link-btn { padding: 2px 0; font-size: 11px; color: #85682f; font-weight: 600; }
.link-btn:disabled { opacity: .36; cursor: not-allowed; }
.link-btn:hover:not(:disabled) { color: #a56b09; text-decoration: underline; }
.beauty-row { margin-bottom: 9px; }
.records-card { background: #fcf8ef; box-shadow: none; }
.record-list { list-style: none; display: flex; flex-direction: column; gap: 8px; margin-top: 10px; }
.record-list li { display: flex; align-items: flex-start; gap: 8px; padding: 8px; border-radius: 8px; background: #fffdf8; border: 1px solid #f1e5ca; }
.record-index { flex: 0 0 20px; height: 20px; display: grid; place-items: center; border-radius: 6px; background: #f7df9f; color: #6a4b10; font-size: 10px; font-weight: 800; }
.record-list strong { display: block; color: #59472b; font-size: 11px; }
.record-list p { margin-top: 2px; color: #96815c; font-size: 10px; line-height: 1.55; overflow-wrap: anywhere; }
.enhancement-card { background: #fdfaf3; }
.compact-title { margin-bottom: 9px; }
.effect-help { margin: 0; padding-left: 17px; display: flex; flex-direction: column; gap: 7px; }
.effect-help li { color: #8b7655; font-size: 11px; line-height: 1.65; }
.effect-help strong { color: #675132; font-weight: 650; }
.effect-block { margin-top: 12px; }
.effect-block:first-of-type { margin-top: 15px; }
.effect-block .slider-row { margin-bottom: 6px; }
.effect-btn { padding: 7px; }
.effect-btn.standalone { margin-top: 13px; }
.effect-btn.active { background: #ffe6a2; color: #553b0d; box-shadow: inset 0 0 0 1px #eac56d; }
.enhance-actions { margin: 16px 0 4px; }
.equalize-block { margin-top: 15px; padding-top: 3px; border-top: 1px solid #f0e4cb; }
.effect-btn:hover:not(:disabled) { transform: translateY(-1px); }
@media (max-width: 1120px) {
  .panel { width: 334px; flex-basis: 334px; padding-left: 14px; padding-right: 14px; }
  .slider-row label { width: 68px; flex-basis: 68px; font-size: 12px; }
}
</style>
