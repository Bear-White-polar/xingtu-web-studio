const USE_MOCK = false
const BASE = '/api'

async function postImage(path, formData) {
  if (USE_MOCK) {
    await new Promise(r => setTimeout(r, 600))
    const file = formData.get('file')
    return new Blob([await file.arrayBuffer()], { type: 'image/jpeg' })
  }
  const res = await fetch(`${BASE}${path}`, { method: 'POST', body: formData })
  if (!res.ok) throw new Error(`接口 ${path} 失败: ${res.status}`)
  return res.blob()
}

export async function callDehaze(blob, strength = 0.75) {
  const fd = new FormData()
  fd.append('file', blob, 'input.jpg')
  fd.append('strength', String(strength))
  return postImage('/dehaze', fd)
}

export async function callBeauty(blob, smoothLevel = 3) {
  const fd = new FormData()
  fd.append('file', blob, 'input.jpg')
  fd.append('smooth_level', String(smoothLevel))

  if (USE_MOCK) {
    await new Promise(r => setTimeout(r, 600))
    return { blob, faceDetected: true }
  }

  const res = await fetch(`${BASE}/beauty`, { method: 'POST', body: fd })
  if (!res.ok) throw new Error(`接口 /beauty 失败: ${res.status}`)
  return {
    blob: await res.blob(),
    faceDetected: res.headers.get('X-Face-Detected') !== 'false',
  }
}

export async function callEqualize(blob) {
  const fd = new FormData()
  fd.append('file', blob, 'input.jpg')
  return postImage('/equalize', fd)
}

export async function callSharpen(blob, amount = 1) {
  const fd = new FormData()
  fd.append('file', blob, 'input.jpg')
  fd.append('amount', String(amount))
  return postImage('/sharpen', fd)
}

export async function callSmooth(blob, level = 1) {
  const fd = new FormData()
  fd.append('file', blob, 'input.jpg')
  fd.append('level', String(level))
  return postImage('/smooth', fd)
}

export async function callWatermark(blob, payload) {
  const fd = new FormData()
  fd.append('file', blob, 'input.jpg')
  fd.append('text', String(payload.text ?? '星图 XingTu'))
  const opacityVal = payload.opacity <= 1
    ? Math.round(payload.opacity * 255)
    : Math.round(payload.opacity)
  fd.append('opacity', String(opacityVal))
  fd.append('position', String(payload.position ?? 'bottom-right'))
  return postImage('/watermark', fd)
}