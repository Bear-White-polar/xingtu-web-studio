import test from 'node:test'
import assert from 'node:assert/strict'
import { applyPixelFilters, buildCurveLUTFromPoints } from '../src/utils/pixelFilters.js'
import { callBeauty } from '../src/api/imageApi.js'
import {
  BEAUTY_DEFAULTS,
  BEAUTY_FIELDS,
  beautyApiForm,
  beautyCacheKey,
  beautyFacesCacheKey,
  createWatermarkDefaults,
  hasBeautyEffect,
  normalizeFaceBeautyMap,
  normalizeBeautyParams,
  summarizeBeautyByFace,
  summarizeBeautyParams,
  watermarkSignature,
} from '../src/utils/beautyParams.js'

function makeImage(width = 13, height = 7) {
  const data = new Uint8ClampedArray(width * height * 4)
  for (let i = 0; i < width * height; i++) {
    data[i * 4] = (i * 17 + 30) % 256
    data[i * 4 + 1] = (i * 7 + 90) % 256
    data[i * 4 + 2] = (i * 13 + 180) % 256
    data[i * 4 + 3] = 255
  }
  return { data, width, height }
}

function runFilters(params, curvePoints = null) {
  const image = makeImage()
  applyPixelFilters(image, params, curvePoints)
  return Uint8ClampedArray.from(image.data)
}

test('基础调色：数值增大后再回到原值，输出逐字节一致', () => {
  const baseline = { ...BEAUTY_DEFAULTS, brightness: 35, contrast: 20, saturation: 18, exposure: 25, temperature: -20 }
  delete baseline.smooth
  delete baseline.whiten
  delete baseline.eye_size
  delete baseline.under_eye
  delete baseline.cheek_tone
  delete baseline.lashes
  delete baseline.lip_color
  delete baseline.nose_bridge
  const first = runFilters(baseline)
  const raised = runFilters({ ...baseline, brightness: 170, exposure: 110, contrast: 90, saturation: 140 })
  assert.notDeepEqual(Array.from(raised), Array.from(first))
  const returned = runFilters(baseline)
  assert.deepEqual(Array.from(returned), Array.from(first))
})

test('基础调色：扩大后的范围都能计算，并不产生越界/NaN 像素', () => {
  const extremes = [
    { brightness: 200, contrast: 200, saturation: 200, exposure: 200, temperature: 200, tint: 200, lightness: 200, hslSat: 200 },
    { brightness: -200, contrast: -100, saturation: -100, exposure: -200, temperature: -200, tint: -200, lightness: -200, hue: -180, hslLight: -100 },
  ]
  for (const params of extremes) {
    const output = runFilters(params)
    assert.equal(output.length, makeImage().data.length)
    assert.ok(output.every(value => Number.isInteger(value) && value >= 0 && value <= 255))
  }
})

test('曲线 LUT 是确定的 256 项映射，端点保持黑白范围', () => {
  const points = [{ x: 0, y: 0.08 }, { x: 0.45, y: 0.58 }, { x: 1, y: 0.94 }]
  const first = Array.from(buildCurveLUTFromPoints(points))
  const second = Array.from(buildCurveLUTFromPoints(points))
  assert.deepEqual(first, second)
  assert.equal(first.length, 256)
  assert.ok(first.every(value => value >= 0 && value <= 255))
  assert.ok(first[200] > first[100])
})

test('美颜滑块的唯一参数表包含 8 项、默认全为 0，并保留独立磨皮/美白', () => {
  assert.equal(BEAUTY_FIELDS.length, 8)
  assert.deepEqual(
    BEAUTY_FIELDS.map(field => field.key),
    ['smooth', 'whiten', 'eye_size', 'under_eye', 'cheek_tone', 'lashes', 'lip_color', 'nose_bridge'],
  )
  assert.equal(BEAUTY_FIELDS.some(field => field.key === 'cheek_texture'), false)
  assert.ok(Object.values(BEAUTY_DEFAULTS).every(value => value === 0))
  assert.equal(hasBeautyEffect(BEAUTY_DEFAULTS), false)
  assert.equal(hasBeautyEffect({ ...BEAUTY_DEFAULTS, smooth: 1 }), true)
  assert.equal(hasBeautyEffect({ ...BEAUTY_DEFAULTS, whiten: 1 }), true)
  const fields = Object.fromEntries(BEAUTY_FIELDS.map(field => [field.key, field]))
  assert.deepEqual([fields.smooth.min, fields.smooth.max], [0, 100])
  assert.deepEqual([fields.whiten.min, fields.whiten.max], [0, 100])
  assert.deepEqual([fields.eye_size.min, fields.eye_size.max], [-50, 50])
  assert.deepEqual([fields.cheek_tone.min, fields.cheek_tone.max], [-100, 100])
})

test('美颜参数会取整、限幅，缓存键与表单参数只取决于规范化后的数值', () => {
  assert.deepEqual(normalizeBeautyParams({ smooth: 100.8, whiten: -8, eye_size: 999, nose_bridge: -999 }), {
    ...BEAUTY_DEFAULTS, smooth: 100, whiten: 0, eye_size: 50, nose_bridge: -100,
  })
  assert.equal(
    beautyCacheKey({ smooth: 28.2, whiten: 35 }),
    beautyCacheKey({ whiten: 35, smooth: 28 }),
  )
  assert.notEqual(beautyCacheKey({ smooth: 28, whiten: 35 }), beautyCacheKey({ smooth: 85, whiten: 35 }))
  assert.equal(beautyCacheKey({ ...BEAUTY_DEFAULTS, smooth: 999 }), beautyCacheKey({ ...BEAUTY_DEFAULTS, smooth: 100 }))
  const form = beautyApiForm({ smooth: 35, whiten: 20, eye_size: -12 })
  assert.equal(form.smooth, '35')
  assert.equal(form.eye_size, '-12')
  assert.equal(typeof form.whiten, 'string')
  assert.equal(Object.keys(form).length, 8)
})

test('美颜记录摘要只显示非零参数，并明确标注正负方向', () => {
  assert.equal(summarizeBeautyParams(BEAUTY_DEFAULTS), '参数全为 0（不改变原图）')
  const summary = summarizeBeautyParams({ smooth: 32, whiten: 24, eye_size: 12, nose_bridge: -8 })
  assert.equal(summary, '磨皮 32 · 美白 24 · 眼睛大小 +12 · 鼻梁立体度 -8')
})

test('分人美颜参数保持每个人独立，缓存键顺序稳定且能区分不同分配', () => {
  const scene = {
    3: { nose_bridge: 35, smooth: 0 },
    1: { smooth: 60, whiten: 20 },
    2: { ...BEAUTY_DEFAULTS },
  }
  const normalized = normalizeFaceBeautyMap(scene)
  assert.deepEqual(Object.keys(normalized), ['1', '2', '3'])
  assert.equal(normalized[1].smooth, 60)
  assert.equal(normalized[3].smooth, 0)
  assert.equal(normalized[3].nose_bridge, 35)
  assert.equal(normalized[2].smooth, 0)
  assert.equal(
    beautyFacesCacheKey(scene),
    beautyFacesCacheKey({ 2: {}, 3: { smooth: 0, nose_bridge: 35 }, 1: { whiten: 20, smooth: 60 } }),
  )
  assert.notEqual(
    beautyFacesCacheKey(scene),
    beautyFacesCacheKey({ 1: { smooth: 60, whiten: 20 }, 2: { nose_bridge: 35 } }),
  )
  assert.match(beautyFacesCacheKey(scene), /^1:.*;2:.*;3:/)
  assert.equal(normalizeFaceBeautyMap({ bad: {}, 0: {} }).bad, undefined)
  assert.equal(Object.keys(normalizeFaceBeautyMap({ bad: {}, 0: {} })).length, 0)
})

test('美颜记录能按人脸分别汇总，未调整的人脸不写入摘要', () => {
  const summary = summarizeBeautyByFace({
    1: { smooth: 30, whiten: 20 },
    2: BEAUTY_DEFAULTS,
    3: { eye_size: 25, nose_bridge: 18 },
  })
  assert.match(summary, /^人脸 1：磨皮 30 · 美白 20；人脸 3：眼睛大小 \+25 · 鼻梁立体度 \+18$/)
  assert.equal(summarizeBeautyByFace({ 1: BEAUTY_DEFAULTS, 2: BEAUTY_DEFAULTS }), '参数全为 0（不改变原图）')
  const same = { ...BEAUTY_DEFAULTS, smooth: 30 }
  assert.equal(summarizeBeautyByFace({ 1: same, 2: same, 3: same }), '全部人脸：磨皮 30')
})

test('callBeauty 会把每个人脸的独立参数写入 multipart 的 face_params 字段', async () => {
  const originalFetch = globalThis.fetch
  let captured
  globalThis.fetch = async (url, options) => {
    captured = { url, form: options.body }
    return new Response(new Blob(['fake-png'], { type: 'image/png' }), {
      status: 200,
      headers: { 'X-Face-Detected': 'true', 'X-Face-Count': '3', 'X-Processing-Ms': '12' },
    })
  }
  try {
    const result = await callBeauty(
      new Blob(['base'], { type: 'image/png' }),
      { ...BEAUTY_DEFAULTS, smooth: 35, eye_size: 20 },
      { 1: { ...BEAUTY_DEFAULTS, smooth: 35 }, 2: { ...BEAUTY_DEFAULTS }, 3: { ...BEAUTY_DEFAULTS, eye_size: 20 } },
    )
    assert.equal(captured.url, '/api/beauty')
    assert.equal(captured.form.get('smooth'), '35')
    assert.equal(captured.form.get('eye_size'), '20')
    const faceParams = JSON.parse(captured.form.get('face_params'))
    assert.deepEqual(Object.keys(faceParams), ['1', '2', '3'])
    assert.equal(faceParams['1'].smooth, 35)
    assert.equal(faceParams['1'].eye_size, 0)
    assert.equal(faceParams['2'].smooth, 0)
    assert.equal(faceParams['2'].eye_size, 0)
    assert.equal(faceParams['3'].smooth, 0)
    assert.equal(faceParams['3'].eye_size, 20)
    assert.equal(result.faceCount, 3)
    assert.equal(result.faceDetected, true)
  } finally {
    globalThis.fetch = originalFetch
  }
})

test('水印默认不加日期/拍摄信息，签名会忽略被关闭的隐藏字段', () => {
  const defaults = createWatermarkDefaults('2026-12-20')
  assert.equal(defaults.brandText, '醒图工坊')
  assert.equal(defaults.showDate, false)
  assert.equal(defaults.showCapture, false)
  assert.equal(defaults.date, '2026-12-20')
  const hiddenChanged = { ...defaults, date: '2030-01-01', capturedAt: '2020-01-01T00:00', location: '某地' }
  assert.equal(watermarkSignature(defaults), watermarkSignature(hiddenChanged))
  assert.notEqual(watermarkSignature(defaults), watermarkSignature({ ...defaults, showDate: true }))
  assert.notEqual(
    watermarkSignature({ ...defaults, showCapture: true, location: '杭州' }),
    watermarkSignature({ ...defaults, showCapture: true, location: '苏州' }),
  )
})
