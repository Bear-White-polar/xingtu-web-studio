// RGB -> HSL (h: 0-360, s: 0-1, l: 0-1)
export function rgbToHsl(r, g, b) {
  r /= 255; g /= 255; b /= 255
  const max = Math.max(r, g, b), min = Math.min(r, g, b)
  let h = 0, s = 0
  const l = (max + min) / 2
  if (max !== min) {
    const d = max - min
    s = l > 0.5 ? d / (2 - max - min) : d / (max + min)
    switch (max) {
      case r: h = (g - b) / d + (g < b ? 6 : 0); break
      case g: h = (b - r) / d + 2; break
      case b: h = (r - g) / d + 4; break
    }
    h *= 60
  }
  return [h, s, l]
}

// HSL -> RGB (返回 0-255)
export function hslToRgb(h, s, l) {
  h = ((h % 360) + 360) % 360
  const c = (1 - Math.abs(2 * l - 1)) * s
  const x = c * (1 - Math.abs(((h / 60) % 2) - 1))
  const m = l - c / 2
  let r = 0, g = 0, b = 0
  if (h < 60) [r, g, b] = [c, x, 0]
  else if (h < 120) [r, g, b] = [x, c, 0]
  else if (h < 180) [r, g, b] = [0, c, x]
  else if (h < 240) [r, g, b] = [0, x, c]
  else if (h < 300) [r, g, b] = [x, 0, c]
  else [r, g, b] = [c, 0, x]
  return [(r + m) * 255, (g + m) * 255, (b + m) * 255]
}

// 由归一化控制点生成 256 LUT（分段线性插值）
export function buildCurveLUTFromPoints(points) {
  const sorted = [...points].sort((a, b) => a.x - b.x)
  const lut = new Uint8Array(256)
  for (let i = 0; i < 256; i++) {
    const x = i / 255
    let y = x
    for (let j = 0; j < sorted.length - 1; j++) {
      const p0 = sorted[j], p1 = sorted[j + 1]
      if (x >= p0.x && x <= p1.x) {
        const t = p1.x === p0.x ? 0 : (x - p0.x) / (p1.x - p0.x)
        y = p0.y + (p1.y - p0.y) * t
        break
      }
    }
    lut[i] = Math.max(0, Math.min(255, Math.round(y * 255)))
  }
  return lut
}

// 核心像素滤镜
export function applyPixelFilters(imageData, params, curvePoints = null) {
  const data = imageData.data
  const {
    brightness = 0,
    contrast = 0,
    saturation = 0,
    exposure = 0,
    temperature = 0,
    tint = 0,
    lightness = 0,
    hue = 0,
    hslSat = 0,
    hslLight = 0,
  } = params

  const brightOffset = brightness * 1.28
  const contrastFactor = (100 + contrast) / 100
  const satFactor = (100 + saturation) / 100
  const exposureFactor = Math.pow(2, exposure / 100)
  const tempFactor = temperature / 100
  const tintFactor = tint / 100
  const lightFactor = lightness / 100
  const lut = curvePoints && curvePoints.length >= 2
  ? buildCurveLUTFromPoints(curvePoints)
  : null

  for (let i = 0; i < data.length; i += 4) {
    let r = data[i], g = data[i + 1], b = data[i + 2]

    // 曝光
    r *= exposureFactor; g *= exposureFactor; b *= exposureFactor
    // 亮度
    r += brightOffset; g += brightOffset; b += brightOffset
    // 对比度
    r = (r - 128) * contrastFactor + 128
    g = (g - 128) * contrastFactor + 128
    b = (b - 128) * contrastFactor + 128
    // 色温
    r *= 1 + tempFactor * 0.25
    b *= 1 - tempFactor * 0.25
    // 色调
    g *= 1 - tintFactor * 0.25
    // 光感（基于当前 luma 的明暗层次微调）
    if (lightFactor !== 0) {
      const luma = 0.299 * r + 0.587 * g + 0.114 * b
      const adj = lightFactor * (luma - 128) * 0.5
      r += adj; g += adj; b += adj
    }
    // 饱和度
    const gray = 0.299 * r + 0.587 * g + 0.114 * b
    r = gray + (r - gray) * satFactor
    g = gray + (g - gray) * satFactor
    b = gray + (b - gray) * satFactor

    // HSL 调整
    if (hue !== 0 || hslSat !== 0 || hslLight !== 0) {
      let [h, s, l] = rgbToHsl(r, g, b)
      h = (h + hue + 360) % 360
      s = Math.max(0, Math.min(1, s + hslSat / 100))
      l = Math.max(0, Math.min(1, l + hslLight / 100))
      ;[r, g, b] = hslToRgb(h, s, l)
    }

    // clamp 后应用曲线
    r = r < 0 ? 0 : r > 255 ? 255 : r
    g = g < 0 ? 0 : g > 255 ? 255 : g
    b = b < 0 ? 0 : b > 255 ? 255 : b

    if (lut) {
      r = lut[Math.round(r)]; g = lut[Math.round(g)]; b = lut[Math.round(b)]
    }

    data[i] = r; data[i + 1] = g; data[i + 2] = b
  }
  return imageData
}