// 美颜参数的唯一说明来源：界面滑块、接口参数与测试都从这里读取范围。
export const BEAUTY_FIELDS = Object.freeze([
  {
    key: 'smooth', label: '磨皮', min: 0, max: 100, default: 0, group: 'skin', signed: false,
    hint: '只对脸部皮肤做保边平滑。已增强中低档强度，0 为不变，数值越高皮肤纹理越柔和；五官、头发和背景不被模糊。',
  },
  {
    key: 'whiten', label: '美白', min: 0, max: 100, default: 0, group: 'skin', signed: false,
    hint: '只调整脸部皮肤的明度与黄度，已增强提亮幅度：数值越高越明亮通透。它不进行模糊，因此可以和磨皮分开控制。',
  },
  {
    key: 'eye_size', label: '眼睛大小', min: -50, max: 50, default: 0, group: 'features', signed: true,
    hint: '在双眼周围做平滑局部形变：正数睁大，负数缩小；上下开合增强更明显，已再次加大幅度，建议从 ±10 开始体验。',
  },
  {
    key: 'under_eye', label: '眼下阴影', min: 0, max: 100, default: 0, group: 'features', signed: false,
    hint: '对双眼下方的阴影做局部提亮，已增强暗部提亮幅度，并轻微中和泛红。',
  },
  {
    key: 'cheek_tone', label: '脸颊色差', min: -100, max: 100, default: 0, group: 'features', signed: true,
    hint: '正数给脸颊增加自然红润（色差），负数减弱脸颊泛红、让肤色更均匀；不影响背景。',
  },
  {
    key: 'lashes', label: '眼睑与睫毛', min: 0, max: 100, default: 0, group: 'features', signed: false,
    hint: '增强眼睑与睫毛附近的局部高频和对比度，让眼周轮廓更清楚；数值过高可能显得妆感偏重。',
  },
  {
    key: 'lip_color', label: '嘴唇颜色', min: 0, max: 100, default: 0, group: 'features', signed: false,
    hint: '仅在唇色区域内增加红色分量和明度，牙齿与周围皮肤由唇色阈值保护。',
  },
  {
    key: 'nose_bridge', label: '鼻梁立体度', min: -100, max: 100, default: 0, group: 'features', signed: true,
    hint: '正数顺着自然受光提亮鼻梁高光并加深原有两侧阴影，负数减弱明暗对比、显得更平；不改变鼻梁位置。',
  },
])

export const BEAUTY_GROUPS = Object.freeze([
  {
    key: 'skin',
    label: '肤质与肤色',
    description: '分别调整皮肤纹理与明亮度。',
  },
  {
    key: 'features',
    label: '五官细节',
    description: '调整眼睛、眼下、脸颊、嘴唇与鼻梁。',
  },
])

export const BEAUTY_DEFAULTS = Object.freeze(
  Object.fromEntries(BEAUTY_FIELDS.map(field => [field.key, field.default])),
)

export function normalizeBeautyParams(params = {}) {
  const result = {}
  for (const field of BEAUTY_FIELDS) {
    const raw = Number(params[field.key] ?? field.default)
    const finite = Number.isFinite(raw) ? raw : field.default
    result[field.key] = Math.min(field.max, Math.max(field.min, Math.round(finite)))
  }
  return result
}

export function beautyApiForm(params) {
  const normalized = normalizeBeautyParams(params)
  return Object.fromEntries(BEAUTY_FIELDS.map(field => [field.key, String(normalized[field.key])]))
}

export function beautyCacheKey(params) {
  const normalized = normalizeBeautyParams(params)
  return BEAUTY_FIELDS.map(field => `${field.key}=${normalized[field.key]}`).join('|')
}

export function hasBeautyEffect(params) {
  const normalized = normalizeBeautyParams(params)
  return BEAUTY_FIELDS.some(field => normalized[field.key] !== field.default)
}

export function summarizeBeautyParams(params) {
  const normalized = normalizeBeautyParams(params)
  const parts = BEAUTY_FIELDS
    .filter(field => normalized[field.key] !== field.default)
    .map(field => {
      const value = normalized[field.key]
      const shown = field.signed && value > 0 ? `+${value}` : String(value)
      return `${field.label} ${shown}`
    })
  return parts.length ? parts.join(' · ') : '参数全为 0（不改变原图）'
}

// 分人美颜：每个人脸 ID 一份独立参数；键在 JavaScript 对象中统一为数字字符串。
export function normalizeFaceBeautyMap(faceParams = {}) {
  const result = {}
  for (const [rawId, params] of Object.entries(faceParams || {})) {
    const id = Number(rawId)
    if (!Number.isInteger(id) || id < 1) continue
    result[id] = normalizeBeautyParams(params)
  }
  return result
}

export function beautyFacesCacheKey(faceParams = {}) {
  const normalized = normalizeFaceBeautyMap(faceParams)
  return Object.keys(normalized)
    .map(Number)
    .sort((a, b) => a - b)
    .map(id => `${id}:${beautyCacheKey(normalized[id])}`)
    .join(';')
}

export function summarizeBeautyByFace(faceParams = {}) {
  const normalized = normalizeFaceBeautyMap(faceParams)
  const ids = Object.keys(normalized).map(Number).sort((a, b) => a - b)
  if (ids.length > 1) {
    const firstKey = beautyCacheKey(normalized[ids[0]])
    if (hasBeautyEffect(normalized[ids[0]]) && ids.every(id => beautyCacheKey(normalized[id]) === firstKey)) {
      return `全部人脸：${summarizeBeautyParams(normalized[ids[0]])}`
    }
  }
  const parts = Object.keys(normalized)
    .map(Number)
    .sort((a, b) => a - b)
    .filter(id => hasBeautyEffect(normalized[id]))
    .map(id => `人脸 ${id}：${summarizeBeautyParams(normalized[id])}`)
  return parts.length ? parts.join('；') : '参数全为 0（不改变原图）'
}

export function formatLocalDate(date = new Date()) {
  const year = date.getFullYear()
  const month = String(date.getMonth() + 1).padStart(2, '0')
  const day = String(date.getDate()).padStart(2, '0')
  return `${year}-${month}-${day}`
}

export function createWatermarkDefaults(today = formatLocalDate()) {
  return {
    brandText: '醒图工坊',
    opacity: 90,
    showDate: false,
    date: today,
    showCapture: false,
    capturedAt: '',
    location: '',
  }
}

// 只把真正可见的字段纳入签名：关闭开关后，隐藏的旧输入不会让预览失效。
export function watermarkSignature(settings) {
  return JSON.stringify([
    String(settings.brandText ?? '').trim(),
    Number(settings.opacity ?? 90),
    Boolean(settings.showDate),
    settings.showDate ? String(settings.date ?? '').trim() : '',
    Boolean(settings.showCapture),
    settings.showCapture ? String(settings.capturedAt ?? '').trim() : '',
    settings.showCapture ? String(settings.location ?? '').trim() : '',
  ])
}
