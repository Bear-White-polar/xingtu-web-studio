# 数字信号与图像处理实践作业

## 团队分工
- **A 同学（前端）**：`frontend/` — 基础调色与界面集成
- **B 同学（后端）**：`backend/routers/basic_dehaze.py` — `/api/dehaze`, `/api/equalize`, `/api/sharpen`, `/api/smooth`
- **C 同学（后端）**：`backend/routers/beauty_watermark.py` — `/api/beauty`, `/api/watermark`

## 接口契约约定
- 所有接口均为 `POST`，路径以 `/api/` 开头。
- 图片上传使用 `multipart/form-data`，字段名 `file`（JPEG/PNG）。
- 成功返回图片二进制流（`image/jpeg` 或 `image/png`），失败返回 `{"detail": "错误信息"}`。
- `/api/beauty` 未检测到人脸时返回原图，并在响应头中附带 `X-Face-Detected: false`。

## 后端本地启动
    cd backend
    python -m venv venv
    # Windows: venv\Scripts\activate  |  Mac/Linux: source venv/bin/activate
    pip install -r requirements.txt
    uvicorn main:app --reload --port 8000

启动后访问 `http://localhost:8000/docs` 查看 Swagger 交互式文档。
