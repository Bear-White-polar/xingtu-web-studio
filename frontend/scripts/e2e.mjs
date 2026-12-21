/**
 * 真实浏览器端到端验收：需要本机 8000（FastAPI）与 5173（Vite）已启动。
 * 运行：npm run test:e2e
 */
import assert from 'node:assert/strict'
import { chromium } from 'playwright-core'
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const here = path.dirname(fileURLToPath(import.meta.url))
const frontendRoot = path.resolve(here, '..')
const root = path.resolve(frontendRoot, '..')
const artifacts = path.join(root, 'artifacts')
fs.mkdirSync(artifacts, { recursive: true })

const APP_URL = process.env.XINGTU_APP_URL || 'http://127.0.0.1:5173/'
const CHROME = process.env.CHROME_PATH || 'C:/Program Files/Google/Chrome/Application/chrome.exe'

const browser = await chromium.launch({ executablePath: CHROME, headless: true })
const context = await browser.newContext({ viewport: { width: 1480, height: 1000 }, acceptDownloads: true })
const page = await context.newPage()
const consoleErrors = []
const failedResponses = []
let beautyRequests = 0
let watermarkRequests = 0
page.on('console', message => { if (message.type() === 'error') consoleErrors.push(message.text()) })
page.on('pageerror', error => consoleErrors.push(error.message))
page.on('response', response => {
  const pathname = new URL(response.url()).pathname
  if (pathname === '/api/beauty') beautyRequests += 1
  if (pathname === '/api/watermark') watermarkRequests += 1
  if (pathname.startsWith('/api/') && response.status() >= 400) failedResponses.push(`${response.status()} ${pathname}`)
})
page.on('dialog', dialog => dialog.accept())

const report = { checks: [], hashes: {}, requests: {} }
function check(name, condition, detail = '') {
  assert.ok(condition, `${name}${detail ? `：${detail}` : ''}`)
  report.checks.push(name)
}
const isBeautyResponse = response => new URL(response.url()).pathname === '/api/beauty'
const isWatermarkResponse = response => new URL(response.url()).pathname === '/api/watermark'

async function settle(target = page) {
  await target.waitForFunction(() => !document.querySelector('.busy-pill'), null, { timeout: 30000 })
  await target.waitForTimeout(40)
}

async function pixelHash(target = page) {
  return target.locator('.preview-canvas').evaluate(canvas => {
    const pixels = canvas.getContext('2d').getImageData(0, 0, canvas.width, canvas.height).data
    let hash = 2166136261
    for (let i = 0; i < pixels.length; i += 1) hash = Math.imul(hash ^ pixels[i], 16777619)
    return `${(hash >>> 0).toString(16)}:${pixels.length}`
  })
}

async function setBeauty(key, value, { network = true } = {}) {
  const responsePromise = network ? page.waitForResponse(isBeautyResponse, { timeout: 30000 }) : null
  await page.getByTestId(`beauty-${key}`).evaluate((element, next) => {
    element.dispatchEvent(new PointerEvent('pointerdown', { bubbles: true }))
    element.value = String(next)
    element.dispatchEvent(new Event('input', { bubbles: true }))
  }, value)
  if (responsePromise) await responsePromise
  else await page.waitForTimeout(280)
  await settle()
}

async function beautyValue(key) {
  return page.getByTestId(`beauty-${key}`).inputValue()
}

async function setRangeByTestId(testId, value, target = page) {
  await target.getByTestId(testId).evaluate((element, next) => {
    element.value = String(next)
    element.dispatchEvent(new Event('input', { bubbles: true }))
  }, value)
}

try {
  await page.goto(APP_URL, { waitUntil: 'networkidle' })
  await page.screenshot({ path: path.join(artifacts, 'ui-welcome.png') })

  // 1. 导入多人脸干净样张，检测前后画布像素必须完全一致。
  await page.locator('header input[type=file]').setInputFiles(path.join(root, 'tests', 'fixtures', 'group-triptych.png'))
  await page.waitForSelector('.preview-canvas')
  const dimensions = await page.locator('.preview-canvas').evaluate(canvas => `${canvas.width}x${canvas.height}`)
  check('导入测试样张尺寸为 840×320', dimensions === '840x320', dimensions)
  const originalHash = await pixelHash()
  report.hashes.original = originalHash

  await page.locator('.tool-item', { hasText: '美颜' }).click()
  check('侧栏提供独立的“增强”工具，美颜面板中不再混入增强控件',
    (await page.locator('.tool-item', { hasText: '增强' }).count()) === 1
      && (await page.locator('#dehaze-slider').count()) === 0)

  // 1.1 不先点“检测”或“预览”，直接拖动滑块：应自动检测并实时显示效果。
  await setBeauty('smooth', 20)
  await page.waitForSelector('.preview-canvas.is-preview')
  check('未手动点检测/预览时，拖动滑块会自动检测并调用美颜后端', (await page.locator('.face-box').count()) === 3 && beautyRequests >= 1)
  check('自动预览后画面真正改变，不再“拖了没效果”', (await pixelHash()) !== originalHash)
  await page.getByTestId('cancel-beauty').click()
  await page.waitForFunction(() => !document.querySelector('.preview-canvas.is-preview'))
  check('自动预览取消后恢复原图并丢弃本次试调参数', (await pixelHash()) === originalHash && (await beautyValue('smooth')) === '0')
  await settle()

  const detectResponse = page.waitForResponse(r => new URL(r.url()).pathname === '/api/faces/detect')
  await page.getByTestId('detect-faces').click()
  const detectPayload = await (await detectResponse).json()
  await settle()
  const boxCount = await page.locator('.face-box').count()
  check('多人脸照片检测出 3 张人脸并显示 3 个框', boxCount === 3 && detectPayload.count === 3, `${boxCount}/${detectPayload.count}`)
  check('检测到每张人脸都有独立的五点定位', detectPayload.faces.every(face => Object.keys(face.landmarks).length === 5))
  check('检测本身不修改照片像素', (await pixelHash()) === originalHash)
  await page.screenshot({ path: path.join(artifacts, 'ui-detected-multiface.png') })

  // 1.2 分人美颜：每个人脸保存自己的参数，请求体中的 face_params 只改目标人脸。
  check('检测后提供“全部人脸”和每个人脸的独立选择按钮', (await page.locator('.face-target').count()) === 4)
  await page.getByTestId('beauty-target-1').click()
  await setBeauty('smooth', 35)
  await page.waitForSelector('.preview-canvas.is-preview')
  const hashFace1Smooth = await pixelHash()
  check('分人预览：仅调整人脸 1 的磨皮也真正改变画面', hashFace1Smooth !== originalHash)

  await page.getByTestId('beauty-target-3').click()
  check('切换到人脸 3 时显示该人的独立参数（初始为 0）', (await beautyValue('smooth')) === '0' && (await beautyValue('lip_color')) === '0')
  await setBeauty('lip_color', 60)
  const hashFace1AndFace3 = await pixelHash()
  check('分人预览：人脸 3 加唇色后得到不同于仅磨皮的新画面', hashFace1AndFace3 !== hashFace1Smooth)

  await page.getByTestId('beauty-target-2').click()
  await setBeauty('whiten', 45)
  const hashThreeDifferentFaces = await pixelHash()
  check('三个人脸使用三组不同参数后画面再次变化', hashThreeDifferentFaces !== hashFace1AndFace3)

  await page.getByTestId('beauty-target-1').click()
  check('切回人脸 1 仍保留其专属磨皮 35', (await beautyValue('smooth')) === '35' && (await beautyValue('whiten')) === '0')
  await page.getByTestId('beauty-target-3').click()
  check('切回人脸 3 仍保留其专属唇色 60', (await beautyValue('lip_color')) === '60' && (await beautyValue('smooth')) === '0')
  await page.screenshot({ path: path.join(artifacts, 'ui-beauty-per-face.png') })
  const copyToAllResponse = page.waitForResponse(isBeautyResponse)
  await page.getByTestId('copy-beauty-to-all').click()
  await copyToAllResponse
  await settle()
  await page.getByTestId('beauty-target-2').click()
  check('“复制到全部人脸”把当前参数同步给其他人', (await beautyValue('lip_color')) === '60' && (await beautyValue('whiten')) === '0')

  await page.getByTestId('cancel-beauty').click()
  await page.waitForFunction(() => !document.querySelector('.preview-canvas.is-preview'))
  check('取消分人试调恢复原图与试调前的独立参数', (await pixelHash()) === originalHash && (await beautyValue('smooth')) === '0')
  await page.getByTestId('beauty-target-all').click()
  await settle()

  // 2. 检测后直接改数值自动开始预览；继续调高、再回到原数值必须得到同一像素结果。
  await setBeauty('smooth', 28)
  await page.waitForSelector('.preview-canvas.is-preview')
  const hashSmooth28 = await pixelHash()
  report.hashes.smooth28 = hashSmooth28
  await setBeauty('whiten', 35)
  const hashSmoothWhiten = await pixelHash()
  report.hashes.smooth28Whiten35 = hashSmoothWhiten
  check('磨皮单独生效并改变像素', hashSmooth28 !== originalHash)
  check('加入美白后结果继续变化', hashSmoothWhiten !== hashSmooth28)

  await setBeauty('smooth', 85)
  const hashSmooth85 = await pixelHash()
  check('继续调高磨皮得到新结果', hashSmooth85 !== hashSmoothWhiten)
  const requestsBeforeReturn = beautyRequests
  await setBeauty('smooth', 28, { network: false })
  const hashReturned = await pixelHash()
  check('磨皮 28→85→28 后回到原先数值的逐像素同一结果', hashReturned === hashSmoothWhiten)
  check('回退到已算过的数值命中预览缓存，不重复叠加处理', beautyRequests === requestsBeforeReturn)

  // 3. 磨皮与美白分别独立生效：只磨皮 / 只美白都与原图以及彼此不同。
  await setBeauty('whiten', 0, { network: false })
  const hashSmoothOnly = await pixelHash()
  check('只磨皮的结果与先前只磨皮的缓存结果一致', hashSmoothOnly === hashSmooth28)
  await setBeauty('smooth', 0)
  check('把磨皮和美白都调回 0 会恢复原图（全 0 首次计算后进入缓存）', (await pixelHash()) === originalHash)
  await setBeauty('whiten', 35)
  const hashWhitenOnly = await pixelHash()
  check('只美白也有独立效果且不同于只磨皮', hashWhitenOnly !== originalHash && hashWhitenOnly !== hashSmoothOnly)
  await setBeauty('smooth', 28, { network: false })
  check('再次切换回组合值仍得到同一结果（缓存命中）', (await pixelHash()) === hashSmoothWhiten)

  // 4. 同时加入五官局部调整，保存已确认前的像素哈希。
  const detailValues = {
    eye_size: 24, under_eye: 55, cheek_tone: 14,
    lashes: 22, lip_color: 30, nose_bridge: 18,
  }
  for (const [key, value] of Object.entries(detailValues)) await setBeauty(key, value)
  const hashPreviewApproved = await pixelHash()
  report.hashes.previewWithAllDetails = hashPreviewApproved
  check('八项参数组合仍产生新结果', hashPreviewApproved !== hashSmoothWhiten)
  check('预览期间人脸框仍覆盖 3 张人脸', (await page.locator('.face-box').count()) === 3)
  await page.waitForFunction(() => !document.querySelector('.toast'), null, { timeout: 7000 }).catch(() => {})
  await page.screenshot({ path: path.join(artifacts, 'ui-beauty-preview.png') })

  // 5. 取消预览：恢复原图、丢弃这次试调参数，可重新开始。
  await page.getByTestId('cancel-beauty').click()
  await page.waitForFunction(() => !document.querySelector('.preview-canvas.is-preview'))
  check('取消预览恢复试调前底图的逐像素结果', (await pixelHash()) === originalHash)
  const afterCancelValues = await Promise.all(Object.keys(detailValues).concat(['smooth', 'whiten']).map(beautyValue))
  check('取消预览丢弃本次试调的滑块值', afterCancelValues.every(value => value === '0'), afterCancelValues.join(','))
  await settle()
  check('取消预览后仍保留已检测的人脸框', (await page.locator('.face-box').count()) === 3)

  // 5.1 手动“预览人脸美颜”按钮仍可用；全 0 时预览就是原图。
  const zeroPreviewResponse = page.waitForResponse(isBeautyResponse)
  await page.getByTestId('preview-beauty').click()
  await zeroPreviewResponse
  await settle()
  await page.waitForSelector('.preview-canvas.is-preview')
  check('手动预览按钮仍能启动，全 0 参数预览等于原图', (await pixelHash()) === originalHash)
  await page.getByTestId('cancel-beauty').click()
  await page.waitForFunction(() => !document.querySelector('.preview-canvas.is-preview'))
  await settle()

  // 6. 取消后直接拖动参数自动预览 → 应用：底图变化、参数归零、新增记录；随后撤销与重做。
  await setBeauty('smooth', 32)
  await page.waitForSelector('.preview-canvas.is-preview')
  await setBeauty('whiten', 24)
  await setBeauty('eye_size', 12)
  await setBeauty('lip_color', 26)
  await setBeauty('nose_bridge', 14)
  await settle()
  const hashApplied = await pixelHash()
  report.hashes.appliedAndRedone = hashApplied
  check('应用前的新一轮预览已改变画布', hashApplied !== originalHash)
  await page.getByTestId('apply-beauty').click()
  await page.waitForFunction(() => !document.querySelector('.preview-canvas.is-preview'))
  await settle()
  check('应用后的效果与应用前预览逐像素相同', (await pixelHash()) === hashApplied)
  check('应用后新增 1 条美颜记录', (await page.locator('.record-list li').count()) === 1)
  const recordText = await page.locator('.record-list li').innerText()
  check('美颜记录保留本次参数摘要', recordText.includes('磨皮 32') && recordText.includes('嘴唇颜色 26'), recordText)
  check('应用后滑块归零，避免再次应用时叠加', (await beautyValue('smooth')) === '0' && (await beautyValue('whiten')) === '0')
  check('应用后人脸框未被烘焙，仍作为独立定位层保留', (await page.locator('.face-box').count()) === 3)
  await page.locator('.panel').evaluate(element => { element.scrollTop = element.scrollHeight })
  await page.screenshot({ path: path.join(artifacts, 'ui-beauty-applied-record.png') })

  await page.getByTestId('undo-beauty').click()
  await settle()
  check('撤销美颜回到应用前的原图状态', (await pixelHash()) === originalHash)
  check('撤销后对应美颜记录被移除', (await page.locator('.record-list li').count()) === 0)

  const redoButton = page.locator('.top-btn', { hasText: '重做' })
  check('撤销后“重做”可用', await redoButton.isEnabled())
  await redoButton.click()
  await settle()
  check('重做恢复同一次美颜的逐像素结果', (await pixelHash()) === hashApplied)
  check('重做后美颜记录恢复为 1 条', (await page.locator('.record-list li').count()) === 1)

  // 7. 纯文字水印：默认“醒图工坊”、日期/拍摄信息按需开启、预览失效、单独导出。
  await page.locator('.tool-item', { hasText: '水印' }).click()
  check('水印默认主文字固定为“醒图工坊”', (await page.getByTestId('watermark-brand').inputValue()) === '醒图工坊')
  await setRangeByTestId('watermark-opacity', 88)
  await page.getByTestId('watermark-show-date').check()
  await page.getByTestId('watermark-date').fill('2026-12-20')
  await page.getByTestId('watermark-show-capture').check()
  await page.getByTestId('watermark-captured-at').fill('2025-06-01T10:30')
  await page.getByTestId('watermark-location').fill('杭州 · 西湖')
  await page.waitForTimeout(80)

  const wmPreviewResponse = page.waitForResponse(isWatermarkResponse)
  await page.getByTestId('generate-watermark').click()
  await wmPreviewResponse
  await settle()
  await page.waitForSelector('.preview-canvas.is-preview')
  const hashWatermarked = await pixelHash()
  report.hashes.watermarkedPreview = hashWatermarked
  check('生成水印后显示纯文字预览且像素变化', hashWatermarked !== hashApplied)
  check('水印预览下“取消预览”按钮出现', await page.getByTestId('cancel-watermark').isVisible())
  await page.screenshot({ path: path.join(artifacts, 'ui-watermark-preview.png') })

  // 调整不透明度：旧水印持续显示，后台用新透明度刷新，不闪消失，也不需要再点生成。
  const opacityResponse = page.waitForResponse(isWatermarkResponse)
  await setRangeByTestId('watermark-opacity', 80)
  await page.waitForTimeout(45)
  const previewStayedDuringOpacity = await page.locator('.preview-canvas.is-preview').count() === 1
  await opacityResponse
  await settle()
  const hashWatermarked80 = await pixelHash()
  check('调整不透明度期间水印保持在画面中，刷新后仍为预览状态',
    previewStayedDuringOpacity && await page.locator('.preview-canvas.is-preview').count() === 1
      && await page.getByTestId('cancel-watermark').isVisible())
  check('不透明度 88→80 实时更新为不同画面，无需再次点击生成', hashWatermarked80 !== hashWatermarked)
  await page.screenshot({ path: path.join(artifacts, 'ui-watermark-opacity-80.png') })

  // 已实时更新的预览可直接导出，不重复请求。
  const wmRequestsBeforeDownload = watermarkRequests
  const downloadPromise = page.waitForEvent('download')
  await page.getByTestId('export-watermark').click()
  const download = await downloadPromise
  const exportPath = path.join(artifacts, 'ui-export-watermarked.png')
  await download.saveAs(exportPath)
  await settle()
  check('导出会复用未被修改的水印预览，不重复调用后端', watermarkRequests === wmRequestsBeforeDownload)
  check('导出文件是 PNG 且命名带时间戳', download.suggestedFilename().endsWith('.png'), download.suggestedFilename())
  check('导出文件非空', fs.statSync(exportPath).size > 10000)

  // 其他水印设置同样实时刷新：修改地点，水印保持显示，导出复用最新预览。
  const locationResponse = page.waitForResponse(isWatermarkResponse)
  await page.getByTestId('watermark-location').fill('苏州 · 平江路')
  await page.waitForTimeout(45)
  const previewStayedDuringLocation = await page.locator('.preview-canvas.is-preview').count() === 1
  await locationResponse
  await settle()
  const hashWatermarkedLocation = await pixelHash()
  check('修改拍摄地点时水印不消失，并自动刷新为最新内容',
    previewStayedDuringLocation && await page.locator('.preview-canvas.is-preview').count() === 1
      && hashWatermarkedLocation !== hashWatermarked80)
  const locationExportRequests = watermarkRequests
  const directDownloadPromise = page.waitForEvent('download')
  await page.locator('.export-btn').click()
  const directDownload = await directDownloadPromise
  const directPath = path.join(artifacts, 'ui-export-updated-location.png')
  await directDownload.saveAs(directPath)
  await settle()
  check('水印实时更新后直接导出复用最新预览，不重复调用后端',
    watermarkRequests === locationExportRequests
      && !fs.readFileSync(directPath).equals(fs.readFileSync(exportPath)))

  // 取消水印预览时恢复未加水印底图；此时导出仍会按当前设置重新生成成品。
  await page.getByTestId('cancel-watermark').click()
  await page.waitForFunction(() => !document.querySelector('.preview-canvas.is-preview'))
  const directResponse = page.waitForResponse(isWatermarkResponse)
  const regeneratedDownloadPromise = page.waitForEvent('download')
  await page.locator('.export-btn').click()
  const regeneratedDownload = await regeneratedDownloadPromise
  await directResponse
  await regeneratedDownload.saveAs(path.join(artifacts, 'ui-export-direct-regenerated.png'))
  await settle()
  check('取消预览后直接导出会按最新参数重新生成成品',
    fs.statSync(path.join(artifacts, 'ui-export-direct-regenerated.png')).size > 10000)

  // 8. 非破坏性裁剪：拖动边框只改选区，始终显示固定原图；拉回原边界并应用后像素回归原图。
  const cropPage = await context.newPage()
  const enhanceRequests = []
  cropPage.on('console', message => { if (message.type() === 'error') consoleErrors.push(`crop: ${message.text()}`) })
  cropPage.on('pageerror', error => consoleErrors.push(`crop: ${error.message}`))
  cropPage.on('response', response => {
    const pathname = new URL(response.url()).pathname
    if (pathname.startsWith('/api/') && response.status() >= 400) failedResponses.push(`${response.status()} ${pathname}`)
    if (pathname === '/api/enhance') enhanceRequests.push(pathname)
  })
  cropPage.on('dialog', dialog => dialog.accept())
  await cropPage.goto(APP_URL, { waitUntil: 'networkidle' })
  await cropPage.locator('header input[type=file]').setInputFiles(path.join(root, 'tests', 'fixtures', 'astronaut.png'))
  await cropPage.waitForSelector('.preview-canvas')
  const cropOriginalHash = await pixelHash(cropPage)
  await cropPage.locator('.tool-item', { hasText: '构图' }).click()
  await cropPage.getByRole('button', { name: '启用裁剪框' }).click()
  await cropPage.waitForSelector('.crop-box')
  await cropPage.waitForTimeout(80)
  const canvasBox = await cropPage.locator('.preview-canvas').boundingBox()
  const cropBoxInitial = await cropPage.locator('.crop-box').boundingBox()
  const intrinsicBeforeCrop = await cropPage.locator('.preview-canvas').evaluate(canvas => `${canvas.width}x${canvas.height}`)
  check('启用裁剪框本身不缩小画布，也不改变原图像素', intrinsicBeforeCrop === '512x512' && (await pixelHash(cropPage)) === cropOriginalHash)

  const handle = await cropPage.locator('.crop-handle.se').boundingBox()
  await cropPage.mouse.move(handle.x + handle.width / 2, handle.y + handle.height / 2)
  await cropPage.mouse.down()
  await cropPage.mouse.move(canvasBox.x + canvasBox.width * 0.68, canvasBox.y + canvasBox.height * 0.62, { steps: 10 })
  await cropPage.mouse.up()
  await cropPage.waitForTimeout(100)
  const canvasBoxShrunk = await cropPage.locator('.preview-canvas').boundingBox()
  const cropBoxShrunk = await cropPage.locator('.crop-box').boundingBox()
  check('缩小裁剪边框时，原图在屏幕上的尺寸保持不变，不再跟着缩小',
    Math.abs(canvasBoxShrunk.width - canvasBox.width) < 0.6
      && Math.abs(canvasBoxShrunk.height - canvasBox.height) < 0.6
      && cropBoxShrunk.width < cropBoxInitial.width - 60)
  check('缩小裁剪框只改变选区，底图像素完全不变', (await pixelHash(cropPage)) === cropOriginalHash)
  await cropPage.screenshot({ path: path.join(artifacts, 'ui-crop-shrunk.png') })

  const handleShrunk = await cropPage.locator('.crop-handle.se').boundingBox()
  await cropPage.mouse.move(handleShrunk.x + handleShrunk.width / 2, handleShrunk.y + handleShrunk.height / 2)
  await cropPage.mouse.down()
  await cropPage.mouse.move(canvasBox.x + canvasBox.width - 0.5, canvasBox.y + canvasBox.height - 0.5, { steps: 12 })
  await cropPage.mouse.up()
  await cropPage.waitForTimeout(120)
  const cropBoxRestored = await cropPage.locator('.crop-box').boundingBox()
  const intrinsicRestored = await cropPage.locator('.preview-canvas').evaluate(canvas => `${canvas.width}x${canvas.height}`)
  check('把裁剪框重新拉回原边界后，选框恢复到整张原图大小',
    Math.abs(cropBoxRestored.width - cropBoxInitial.width) < 1.6
      && Math.abs(cropBoxRestored.height - cropBoxInitial.height) < 1.6
      && intrinsicRestored === '512x512')
  check('拉回原边界后底图逐像素回归原图', (await pixelHash(cropPage)) === cropOriginalHash)
  await cropPage.getByRole('button', { name: '应用裁剪 / 旋转' }).click()
  await settle(cropPage)
  check('完整选区点应用后仍保持原始尺寸与原始像素，不发生隐性缩小',
    (await pixelHash(cropPage)) === cropOriginalHash
      && (await cropPage.locator('.preview-canvas').evaluate(canvas => `${canvas.width}x${canvas.height}`)) === '512x512')

  // 9. 独立图像增强：数值即时预览、不同效果叠加、同层修改不重复、取消可恢复。
  await cropPage.locator('.tool-item', { hasText: '增强' }).click()
  check('图像增强拥有独立面板，不与美颜控件混在一起',
    (await cropPage.locator('.beauty-card').count()) === 0
      && (await cropPage.getByTestId('enhance-dehaze').isVisible())
      && (await cropPage.locator('.panel-title').innerText()) === '图像增强')
  async function setEnhance(testId, value, { network = true } = {}) {
    const responsePromise = network
      ? cropPage.waitForResponse(r => new URL(r.url()).pathname === '/api/enhance', { timeout: 30000 })
      : null
    await setRangeByTestId(testId, value, cropPage)
    if (responsePromise) await responsePromise
    else await cropPage.waitForTimeout(320)
    await settle(cropPage)
  }

  await setEnhance('enhance-dehaze', 15)
  const hashDehazeLow = await pixelHash(cropPage)
  check('去雾：拖动数值立即自动添加该效果并显示预览', hashDehazeLow !== cropOriginalHash && await cropPage.locator('.preview-canvas.is-preview').count() === 1)
  await setEnhance('enhance-dehaze', 90)
  const hashDehazeHigh = await pixelHash(cropPage)
  check('去雾：数值 15→90 后效果发生明显变化，滑块不再是摆设', hashDehazeHigh !== hashDehazeLow)
  const enhanceRequestsBeforeReturn = enhanceRequests.length
  await setEnhance('enhance-dehaze', 15, { network: false })
  check('去雾：数值回到 15 得到同一预览，并命中会话缓存',
    (await pixelHash(cropPage)) === hashDehazeLow
      && enhanceRequests.length === enhanceRequestsBeforeReturn)

  // 保持去雾 15，再添加锐化 2：预览必须同时包含两种效果，而不是用锐化替换去雾。
  await setEnhance('enhance-sharpen', 2.0)
  const hashDehazePlusSharpen = await pixelHash(cropPage)
  check('去雾保持启用时添加锐化，组合预览与仅去雾不同',
    hashDehazePlusSharpen !== hashDehazeLow && await cropPage.locator('.preview-canvas.is-preview').count() === 1)
  check('去雾与锐化同时处于启用状态',
    (await cropPage.getByTestId('enhance-toggle-dehaze').innerText()) === '移除去雾'
      && (await cropPage.getByTestId('enhance-toggle-sharpen').innerText()) === '移除锐化'
      && (await cropPage.locator('.workflow-state').innerText()).includes('正在预览：去雾 + 锐化'))
  await cropPage.waitForFunction(() => !document.querySelector('.toast'), null, { timeout: 7000 }).catch(() => {})
  await cropPage.screenshot({ path: path.join(artifacts, 'ui-enhance-panel.png') })

  await cropPage.getByTestId('apply-enhance').click()
  await settle(cropPage)
  check('应用后结果等于预览，且保留两层增强用于继续调整',
    (await pixelHash(cropPage)) === hashDehazePlusSharpen
      && (await cropPage.locator('.workflow-state').innerText()).includes('已应用：去雾 + 锐化'))

  // 已应用后再调去雾：从原始干净基底重算整个组合，不是在已有结果上再叠一次。
  await setEnhance('enhance-dehaze', 30)
  const hashAdjustedStack = await pixelHash(cropPage)
  check('已应用的增强可继续调整，调整后画面改变', hashAdjustedStack !== hashDehazePlusSharpen)
  await cropPage.getByTestId('cancel-enhance').click()
  await cropPage.waitForFunction(() => !document.querySelector('.preview-canvas.is-preview'))
  await settle(cropPage)
  check('取消再次调整恢复上次已应用结果与参数',
    (await pixelHash(cropPage)) === hashDehazePlusSharpen
      && (await cropPage.getByTestId('enhance-dehaze').inputValue()) === '15'
      && (await cropPage.getByTestId('enhance-toggle-sharpen').innerText()) === '移除锐化')

  // 从已应用的去雾+锐化组合中移除锐化：应得到与最初“仅去雾15”相同的像素，而非再叠加一层去雾。
  const enhanceRequestsBeforeRemove = enhanceRequests.length
  await cropPage.getByTestId('enhance-toggle-sharpen').click()
  await cropPage.waitForTimeout(300)
  await settle(cropPage)
  check('移除锐化后回到同一干净基底上的“仅去雾15”结果，不残留也不重复叠加',
    (await pixelHash(cropPage)) === hashDehazeLow
      && enhanceRequests.length === enhanceRequestsBeforeRemove)

  await cropPage.getByTestId('apply-enhance').click()
  await settle(cropPage)
  check('重新应用仅去雾结果仍然只含一层去雾', (await pixelHash(cropPage)) === hashDehazeLow)

  // 在已应用的去雾上添加平滑 1→5：每种增强可叠加，数值越高柔化越强。
  await setEnhance('enhance-smooth', 1)
  const hashDehazeSmooth1 = await pixelHash(cropPage)
  await setEnhance('enhance-smooth', 5)
  const hashDehazeSmooth5 = await pixelHash(cropPage)
  check('去雾保持启用时平滑 1 与 5 均改变画面且强度不同结果不同',
    hashDehazeSmooth1 !== hashDehazeLow && hashDehazeSmooth5 !== hashDehazeLow
      && hashDehazeSmooth5 !== hashDehazeSmooth1)
  check('去雾与平滑同时启用', (await cropPage.locator('.workflow-state').innerText()).includes('正在预览：去雾 + 平滑'))
  await cropPage.getByTestId('cancel-enhance').click()
  await cropPage.waitForFunction(() => !document.querySelector('.preview-canvas.is-preview'))
  await settle(cropPage)
  check('取消平滑试调保留已应用的去雾结果', (await pixelHash(cropPage)) === hashDehazeLow)

  // 直方图均衡化也进入同一效果栈：可叠加、可独立移除、重复开关不会累计。
  const equalizeAddResponse = cropPage.waitForResponse(r => new URL(r.url()).pathname === '/api/enhance', { timeout: 30000 })
  await cropPage.getByTestId('enhance-toggle-equalize').click()
  await equalizeAddResponse
  await settle(cropPage)
  const hashDehazeEqualized = await pixelHash(cropPage)
  check('直方图均衡化作为效果层叠加在已应用的去雾上，并产生不同画面',
    hashDehazeEqualized !== hashDehazeLow
      && await cropPage.locator('.preview-canvas.is-preview').count() === 1
      && (await cropPage.locator('.workflow-state').innerText()).includes('正在预览：去雾 + 直方图均衡化')
      && (await cropPage.getByTestId('enhance-toggle-equalize').innerText()) === '移除直方图均衡化')
  await cropPage.getByTestId('enhance-toggle-equalize').click()
  await cropPage.waitForTimeout(300)
  await settle(cropPage)
  check('移除直方图均衡化后回到同一去雾结果，不会残留二次均衡',
    (await pixelHash(cropPage)) === hashDehazeLow
      && (await cropPage.getByTestId('enhance-toggle-equalize').innerText()) === '添加直方图均衡化')
  await cropPage.getByTestId('enhance-toggle-equalize').click()
  await cropPage.waitForTimeout(300)
  await settle(cropPage)
  check('再次添加直方图均衡化得到同一结果，不因重复开关而累计',
    (await pixelHash(cropPage)) === hashDehazeEqualized)
  await cropPage.getByTestId('apply-enhance').click()
  await settle(cropPage)
  check('应用去雾 + 直方图均衡化后保留两种效果状态',
    (await pixelHash(cropPage)) === hashDehazeEqualized
      && (await cropPage.locator('.workflow-state').innerText()).includes('已应用：去雾 + 直方图均衡化'))
  await cropPage.getByTestId('enhance-toggle-equalize').click()
  await cropPage.waitForTimeout(300)
  await settle(cropPage)
  check('已应用后移除直方图均衡化仍回到同一仅去雾结果',
    (await pixelHash(cropPage)) === hashDehazeLow)
  await cropPage.getByTestId('apply-enhance').click()
  await settle(cropPage)
  check('应用移除均衡化后的画面等于仅去雾结果', (await pixelHash(cropPage)) === hashDehazeLow)

  // 去掉最后一个效果：预览回到原图，应用后从底图清除全部增强。
  await cropPage.getByTestId('enhance-toggle-dehaze').click()
  await cropPage.waitForTimeout(260)
  await settle(cropPage)
  check('移除最后一个增强时实时预览回到原图', (await pixelHash(cropPage)) === cropOriginalHash)
  await cropPage.getByTestId('apply-enhance').click()
  await settle(cropPage)
  check('应用清除后底图回到未增强原图', (await pixelHash(cropPage)) === cropOriginalHash)

  const undoEnhanceButton = cropPage.locator('.top-btn', { hasText: '撤销' })
  await undoEnhanceButton.click()
  await settle(cropPage)
  check('撤销上一次应用回到仅去雾的已应用状态', (await pixelHash(cropPage)) === hashDehazeLow)

  check('浏览器控制台无运行时错误', consoleErrors.length === 0, consoleErrors.join('\n'))
  check('所有 API 请求均成功', failedResponses.length === 0, failedResponses.join(', '))
  report.requests = { beauty: beautyRequests, watermark: watermarkRequests }
  report.exportFiles = [path.relative(root, exportPath), path.relative(root, directPath)]
  report.consoleErrors = consoleErrors
  fs.writeFileSync(path.join(artifacts, 'e2e-report.json'), JSON.stringify(report, null, 2))
  console.log(JSON.stringify(report, null, 2))
} catch (error) {
  await page.screenshot({ path: path.join(artifacts, 'ui-e2e-failure.png') }).catch(() => {})
  console.error('E2E FAILED:', error)
  console.error('Console errors:', consoleErrors)
  process.exitCode = 1
} finally {
  await browser.close()
}
