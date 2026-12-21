# 醒图工坊前端

Vue 3 + Vite 单页应用。完整的功能说明、启动方式与验收记录请看[项目根目录 README](../README.md)。

```powershell
npm install
npm run dev -- --host 127.0.0.1 --port 5173
```

常用脚本：

- `npm run build`：生产构建到 `dist/`。
- `npm run test:unit`：Node 内置测试，验证调色可逆、美颜参数范围与缓存键、水印签名。
- `npm run test:e2e`：在已启动前后端的前提下，用本机 Chrome 执行真实界面验收。

前端开发服务器将 `/api` 代理到 `http://127.0.0.1:8000`。如 Chrome 不在默认位置，可给 e2e 命令设置 `CHROME_PATH`。
