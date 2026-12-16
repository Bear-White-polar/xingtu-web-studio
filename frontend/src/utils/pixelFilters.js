// 亮度/对比度/饱和度/曝光/色温/色调 的像素级实现
export function applyPixelFilters(imageData, params) {
  const data = imageData.data
  const {
    brightness = 0,   // -100 ~ 100 偏移量
    contrast = 0,     // -100 ~ 100
    saturation = 0,   // -100 ~ 100
    exposure = 0,     // -100 ~ 100，按 2^(ev) 缩放
    temperature = 0,  // -100 ~ 100 暖/冷
    tint = 0,         // -100 ~ 100 绿/洋红
  } = params

  // 映射到算法系数
  const brightOffset = brightness * 1.28
  const contrastFactor = (100 + contrast) / 100
  const satFactor = (100 + saturation) / 100
  const exposureFactor = Math.pow(2, exposure / 100) // ev 缩放
  const tempFactor = temperature / 100
  const tintFactor = tint / 100

  for (let i = 0; i < data.length; i += 4) {
    let r = data[i], g = data[i + 1], b = data[i + 2]

    // 曝光：整体乘性缩放
    r *= exposureFactor
    g *= exposureFactor
    b *= exposureFactor

    // 亮度：整体加性偏移
    r += brightOffset
    g += brightOffset
    b += brightOffset

    // 对比度：以 128 为中心拉伸
    r = (r - 128) * contrastFactor + 128
    g = (g - 128) * contrastFactor + 128
    b = (b - 128) * contrastFactor + 128

    // 色温：R/B 反向增益
    r *= 1 + tempFactor * 0.25
    b *= 1 - tempFactor * 0.25

    // 色调：G 通道反向增益（绿-洋红轴）
    g *= 1 - tintFactor * 0.25

    // 饱和度：按灰度混合
    const gray = 0.299 * r + 0.587 * g + 0.114 * b
    r = gray + (r - gray) * satFactor
    g = gray + (g - gray) * satFactor
    b = gray + (b - gray) * satFactor

    // 截断到 0-255
    data[i] = r < 0 ? 0 : r > 255 ? 255 : r
    data[i + 1] = g < 0 ? 0 : g > 255 ? 255 : g
    data[i + 2] = b < 0 ? 0 : b > 255 ? 255 : b
  }
  return imageData
}

// 锐化：拉普拉斯 3x3 卷积核
export function sharpenCanvas(sourceCanvas, targetCanvas, amount = 1) {
  const ctx = sourceCanvas.getContext('2d')
  const w = sourceCanvas.width, h = sourceCanvas.height
  const src = ctx.getImageData(0, 0, w, h)
  const dst = new ImageData(new Uint8ClampedArray(src.data), w, h)
  const s = src.data, d = dst.data
  const k = amount
  // 简化拉普拉斯核：中心 1 + 4k，上下左右 -k
  for (let y = 1; y < h - 1; y++) {
    for (let x = 1; x < w - 1; x++) {
      const idx = (y * w + x) * 4
      for (let c = 0; c < 3; c++) {
        const center = s[idx + c]
        const sum = center * (1 + 4 * k)
          - (s[idx - 4 + c] + s[idx + 4 + c] + s[idx - w * 4 + c] + s[idx + w * 4 + c]) * k
        d[idx + c] = sum < 0 ? 0 : sum > 255 ? 255 : sum
      }
    }
  }
  targetCanvas.getContext('2d').putImageData(dst, 0, 0)
}

// 平滑：3x3 均值滤波（也可以换高斯核）
export function smoothCanvas(sourceCanvas, targetCanvas, radius = 1) {
  const ctx = sourceCanvas.getContext('2d')
  const w = sourceCanvas.width, h = sourceCanvas.height
  const src = ctx.getImageData(0, 0, w, h)
  const dst = new ImageData(new Uint8ClampedArray(src.data), w, h)
  const s = src.data, d = dst.data
  const r = radius
  for (let y = r; y < h - r; y++) {
    for (let x = r; x < w - r; x++) {
      let sr = 0, sg = 0, sb = 0, count = 0
      for (let dy = -r; dy <= r; dy++) {
        for (let dx = -r; dx <= r; dx++) {
          const idx = ((y + dy) * w + (x + dx)) * 4
          sr += s[idx]; sg += s[idx + 1]; sb += s[idx + 2]; count++
        }
      }
      const idx = (y * w + x) * 4
      d[idx] = sr / count; d[idx + 1] = sg / count; d[idx + 2] = sb / count
    }
  }
  targetCanvas.getContext('2d').putImageData(dst, 0, 0)
}