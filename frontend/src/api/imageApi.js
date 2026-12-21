import { beautyApiForm, normalizeFaceBeautyMap } from '../utils/beautyParams.js'

const BASE = '/api'

async function failureMessage(res, path) {
  let detail = ''
  try {
    const data = await res.json()
    if (typeof data.detail === 'string') detail = data.detail
  } catch {
    // 非 JSON 错误响应只保留 HTTP 状态。
  }
  if (!detail && res.status >= 500) detail = '后端服务可能未启动，请确认 FastAPI 正在 127.0.0.1:8000 运行'
  return `接口 ${path} 失败（${res.status}）${detail ? `：${detail}` : ''}`
}

async function requestForm(path, formData) {
  let res
  try {
    res = await fetch(`${BASE}${path}`, { method: 'POST', body: formData })
  } catch {
    throw new Error('无法连接后端服务，请确认 FastAPI 已在 8000 端口启动')
  }
  if (!res.ok) throw new Error(await failureMessage(res, path))
  return res
}

async function postImage(path, formData) {
  return (await requestForm(path, formData)).blob()
}

function imageForm(blob) {
  const fd = new FormData()
  fd.append('file', blob, 'input.png')
  return fd
}

export async function detectFaces(blob) {
  const res = await requestForm('/faces/detect', imageForm(blob))
  return res.json()
}

export async function callBeauty(blob, params, faceParams = null) {
  const fd = imageForm(blob)
  const fields = beautyApiForm(params)
  for (const [key, value] of Object.entries(fields)) fd.append(key, value)
  if (faceParams) fd.append('face_params', JSON.stringify(normalizeFaceBeautyMap(faceParams)))
  const res = await requestForm('/beauty', fd)
  return {
    blob: await res.blob(),
    faceDetected: res.headers.get('X-Face-Detected') === 'true',
    faceCount: Number(res.headers.get('X-Face-Count') || 0),
    processingMs: Number(res.headers.get('X-Processing-Ms') || 0),
  }
}

export async function callDehaze(blob, strength = 0.75) {
  const fd = imageForm(blob)
  fd.append('strength', String(strength))
  return postImage('/dehaze', fd)
}

export async function callEqualize(blob) {
  return postImage('/equalize', imageForm(blob))
}

export async function callSharpen(blob, amount = 1) {
  const fd = imageForm(blob)
  fd.append('amount', String(amount))
  return postImage('/sharpen', fd)
}

export async function callSmooth(blob, level = 1) {
  const fd = imageForm(blob)
  fd.append('level', String(level))
  return postImage('/smooth', fd)
}

export async function callEnhance(blob, snapshot) {
  const fd = imageForm(blob)
  fd.append('dehaze_strength', snapshot.dehazeOn ? String(Number(snapshot.dehazeStrength) / 100) : '0')
  fd.append('equalize', snapshot.equalizeOn ? '1' : '0')
  fd.append('smooth_level', snapshot.smoothOn ? String(snapshot.smoothLevel) : '0')
  fd.append('sharpen_amount', snapshot.sharpenOn ? String(snapshot.sharpenAmount) : '0')
  return postImage('/enhance', fd)
}

export async function callWatermark(blob, settings) {
  const fd = imageForm(blob)
  fd.append('brand_text', String(settings.brandText).trim())
  fd.append('opacity', String(settings.opacity))
  fd.append('show_date', String(Boolean(settings.showDate)))
  fd.append('date', settings.showDate ? String(settings.date || '') : '')
  fd.append('show_capture', String(Boolean(settings.showCapture)))
  fd.append('captured_at', settings.showCapture ? String(settings.capturedAt || '') : '')
  fd.append('location', settings.showCapture ? String(settings.location || '') : '')
  return postImage('/watermark', fd)
}
