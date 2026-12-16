# 数字信号与图像处理实践作业（醒图 Web 修图工坊）

## 团队分工
- **A 同学（前端）**：`frontend/` — 基础调色与界面集成
- **B 同学（后端）**：`backend/routers/basic_dehaze.py` — `/api/dehaze`, `/api/equalize`, `/api/sharpen`, `/api/smooth`
- **C 同学（后端）**：`backend/routers/beauty_watermark.py` — `/api/beauty`, `/api/watermark`

## 接口契约约定
- 所有接口均为 `POST`，路径以 `/api/` 开头。
- 图片上传使用 `multipart/form-data`，字段名 `file`（JPEG/PNG）。
- 成功返回图片二进制流（`image/jpeg` 或 `image/png`），失败返回 `{"detail": "错误信息"}`。
- `/api/beauty` 未检测到人脸时返回原图，并在响应头中附带 `X-Face-Detected: false`。

## C 同学后端模块说明（美颜与水印）
- **`POST /api/beauty`（人脸检测 + 局部美颜）**
  - 参数：`file`（图片）、`smooth_level`（整数 `1~5`，默认 `3`）。
  - 实现：基于 MediaPipe FaceMesh 进行人脸检测（支持多人脸），构建带五官保护（自动抠除眼睛、眉毛、嘴唇区域）的羽化皮肤掩码；采用分辨率自适应双边滤波磨皮并在 LAB 空间进行局部美白提亮，仅对人脸皮肤生效，背景与五官保持原图锐度。
- **`POST /api/watermark`（可见半透明水印）**
  - 参数：`file`（图片）、`text`（水印文字，默认 `"醒图工坊"`）、`opacity`（透明度 `0~255`，默认 `100`）、`position`（`bottom-right` / `bottom-left` / `top-right` / `top-left` / `center`，默认 `bottom-right`）。
  - 实现：基于 Pillow 的 RGBA 透明图层叠加绘制自适应字号的中英文水印，并添加淡阴影以兼顾浅色与深色背景的可读性。

## 后端本地启动
建议使用 **Python 3.10**（或通过 Conda 创建 Python 3.10 环境，确保 `mediapipe` 兼容）：

    cd backend
    pip install -r requirements.txt
    uvicorn main:app --reload --port 8000

启动后访问 `http://localhost:8000/docs` 查看 Swagger 交互式文档。
