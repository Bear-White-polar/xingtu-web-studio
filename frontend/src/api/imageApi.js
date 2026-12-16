const USE_MOCK = true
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
  return postImage('/beauty', fd)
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
  Object.entries(payload).forEach(([k, v]) => fd.append(k, String(v)))
  return postImage('/watermark', fd)
}