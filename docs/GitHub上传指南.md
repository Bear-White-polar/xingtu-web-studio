# 将当前版本上传到自己的 GitHub 仓库

> 适用目录：`E:\Projects\xingtu-web-studio`。
> 当前本地分支：`feat/beauty-watermark`；当前 `origin` 指向原有的 `github.com/Bear-White-polar/xingtu-web-studio.git`。
> **如果那不是你的个人仓库，不要直接 `git push origin` 到团队仓库。** 新建自己的仓库并添加另一个远程（下面用 `mine`），不会破坏原来的 `origin`。

## 1. 先记住三条结论

1. **不需要为了上传而删除任何测试、测试夹具、模型、依赖声明或说明文档。** 相反，当前版本的 pytest、Node 测试和真实 Chrome E2E 依赖这些文件，删掉后测试会失败或 README 图片失效。
2. **真正不需要上传的是本机生成的环境与缓存**：`.venv/`、`node_modules/`、`__pycache__/`、`.pytest_cache/`、`dist/`、`.idea/`、`.vscode/`、日志和任何 `.env` 密钥。它们已在 `.gitignore` / `frontend/.gitignore` 中排除，Git 不会提交。
3. **保留现有目录层级整体上传。** 不要把所有文件摊平成一层，也不要手动复制 `.git/` 文件夹。正确做法是在项目根目录用 Git 提交与 `push`。

## 2. 文件去留清单

### 2.1 必须保留并提交：运行所需

| 路径 | 用途 |
|---|---|
| `backend/main.py`、`backend/routers/`、`backend/services/` | FastAPI 入口、接口、检测 / 美颜 / 水印算法 |
| `backend/models/face_detection_yunet_2023mar.onnx`、`LICENSE-yunet.txt`、`models/README.md` | 人脸检测运行所需模型（约 229 KB）及许可，必须保留 |
| `backend/requirements.txt` | 后端运行依赖 |
| `frontend/src/`、`frontend/index.html`、`frontend/public/` | 前端源码、入口、图标 |
| `frontend/package.json`、`frontend/package-lock.json` | 前端依赖与脚本；锁文件保证别人安装同一版本 |
| `frontend/vite.config.js`、`frontend/jsconfig.json`、`frontend/.gitignore` | 前端构建 / 开发代理 / 路径配置与忽略规则 |
| `.gitignore` | 防止本机环境、依赖和缓存误上传 |
| `README.md`、`frontend/README.md` | 项目总说明与前端入口说明 |
| `docs/` | 改进总结、技术验收、GitHub 上传指南 |
| `tests/fixtures/astronaut.png`、`group-triptych.png` | 文档图片与测试样张来源；E2E / 后端测试需要 |

### 2.2 建议保留并提交：测试与验证据

| 路径 | 为什么保留 |
|---|---|
| `backend/requirements-dev.txt` | pytest / HTTP 测试客户端等开发测试依赖；其他电脑复现测试需要 |
| `backend/tests/` | 后端算法与接口回归（68 项） |
| `frontend/tests/`、`frontend/scripts/e2e.mjs` | 前端工具测试（10 项）和真实 Chrome 验收（85 项断言） |
| `tests/fixtures/` | E2E 上传的输入图、去雾真实回归图；缺少图片测试无法运行 |
| `artifacts/`（17 个文件，约 6.4 MB） | README / 验收文档直接引用的截图、导出成品和三联对比图，以及 `e2e-report.json`；保留后 GitHub 的项目主页和文档图片能正常显示 |
| `frontend/scripts/e2e.mjs` 所用 `playwright-core` | 已在 `frontend/package.json` 的 devDependencies 与锁文件中声明，无需另装浏览器 |

`artifacts/` **不是运行程序所必需**，但当前 README、验收文档与改进总结都引用它；除非同时调整文档图片链接，否则不要只删除其中一部分。若追求极简仓库，可把整个 `artifacts/` 改成单独存放截图的分支 / Release，同时更新文档链接；目前最省事、最完整的做法是保留现有 17 个文件。

**图片授权提醒：** `tests/fixtures/astronaut.png` 与由其派生的图片属于公开测试素材（来源见 `tests/fixtures/README.md`）；`tests/fixtures/hazy-rocket.png` 以及 `artifacts/dehaze-improvement-comparison.png` 中的火箭画面是从你提供的截图裁出的。如果仓库设为**公开**且你对这张火箭截图没有公开再分发授权，请将它替换为你自己拍摄的雾天照片（同步更新测试断言或跳过对应夹具测试），或先将仓库设为私有。仅删图而不改测试会使 `test_dehaze_quality.py` 失败。

### 2.3 不要上传：本机生成，可随时重建

| 路径 | 原因 |
|---|---|
| `.venv/`、`backend/.venv/` 或其他虚拟环境 | 本机 Python 可执行文件、依赖，体积大且换系统不可用；别人按 README 新建即可 |
| `frontend/node_modules/` | `npm install` 可重建，文件数量巨大 |
| `frontend/dist/` | `npm run build` 可重建，不应作为源码提交 |
| `__pycache__/`、`*.pyc`、`.pytest_cache/` | Python 解释器 / pytest 自动生成缓存 |
| `.idea/`、`.vscode/` | 个人编辑器配置，不属于项目 |
| `test-results/`、`playwright-report/`、`*.log` | 测试临时输出；本次验收日志已经清理 |
| `.env`、任何密钥 / Token / 密码 | 敏感信息不能进 Git；当前项目本地运行无需 `.env` |
| `.git/` 目录 | Git 自己管理；不要手动拷贝或网页上传它，用 `git push` 上传历史即可 |

这些忽略项已写入根目录 `.gitignore` 与 `frontend/.gitignore`。无需为它们逐个执行删除，正常 `git add -A` 不会添加被忽略文件。

## 3. 推荐操作：Git 命令行上传

### 第 1 步：检查当前工作区

```powershell
cd E:\Projects\xingtu-web-studio
git status --short
git remote -v
```

当前预期会看到许多已修改文件与未跟踪的新目录（`backend/tests/`、`backend/services/`、`docs/`、`artifacts/` 等）；这是本次多轮修改，**还没有提交**。构建缓存和 `.venv`、`node_modules` 不应出现在待提交列表。

### 第 2 步：在自己的 GitHub 上创建空仓库

浏览器打开 GitHub → New repository → 输入自己的仓库名（例如 `xingtu-web-studio`）→ 选择 Public / Private → **不要勾选**“Add a README file”“Add .gitignore”“Choose a license”（保持空仓库，避免首次推送冲突）→ Create。

### 第 3 步：提交当前所有有效源码和文档

```powershell
git add -A
git status --short
git commit -m "feat: complete beauty, watermark and image enhancement improvements"
```

`git add -A` 会添加当前所有未被忽略的有效改动，包括新增的 `backend/services/`、`backend/models/`、`backend/tests/`、`frontend/src/utils/beautyParams.js`、`frontend/tests/`、`frontend/scripts/`、`docs/`、`tests/fixtures/`、`artifacts/`。提交前看一遍 `git status --short`：不应出现 `.venv`、`node_modules`、`dist`、`.idea`、日志。Windows 的 `LF will be replaced by CRLF` 只是换行符提示，不是错误。

> 如果 Git 提示需要身份：
> ```powershell
> git config --global user.name "你的名字"
> git config --global user.email "你的 GitHub 邮箱"
> ```
> 然后重新执行 `git commit`。

### 第 4 步：添加自己的远程并推送

**不要直接覆盖现有 `origin`**，先把它保留，另加名为 `mine` 的远程：

```powershell
git remote add mine https://github.com/<你的GitHub用户名>/<你的仓库名>.git
git remote -v
git push -u mine feat/beauty-watermark:main
```

说明：

- 本地当前在 `feat/beauty-watermark` 分支；最后一段 `:main` 表示“把本地当前分支推到我自己仓库的 `main` 分支”。这样 GitHub 默认分支就是完整现版本。
- 如果 `git remote add mine` 提示 `remote mine already exists`，用 `git remote set-url mine <地址>`。
- 如果 GitHub 仓库用 HTTPS，Windows 的 Git Credential Manager 一般会弹出浏览器登录；也可以换成你已配置的 SSH 地址 `git@github.com:<用户名>/<仓库名>.git`。不要把个人访问 Token 写进远程 URL 或提交到文件。
- 如果 `push` 被拒绝并提示远程已有提交，通常是因为创建仓库时勾选了 README / .gitignore。最省事是删掉刚建的空内容后重新建一个完全空的仓库；或者自行 `git pull --allow-unrelated-histories mine main` 解决冲突后再推。
- 如果你确认现有 `origin` 就是**自己的个人仓库**，也可以直接用 `git push -u origin feat/beauty-watermark:main`，或在 GitHub 上把你的个人仓库设为新的 `origin`。若它是团队仓库，请走上面的 `mine` 路线或 Fork，不要强推。

推送后刷新 GitHub 页面，应能看到根目录 `README.md` 中的截图，以及 `backend/`、`frontend/`、`docs/`、`tests/`、`artifacts/`。不需要上传 `dist`：别人拉取后按 README 安装依赖、启动即可。

### 第 5 步（可选）：在另一台电脑验证克隆

```powershell
git clone https://github.com/<你的用户名>/<你的仓库名>.git
cd <你的仓库名>
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
.\.venv\Scripts\python.exe -m pip install -r backend\requirements-dev.txt
Set-Location frontend
npm ci
```

`npm ci` 按锁文件安装依赖；`npm install` 也可用。虚拟环境和 `node_modules` 由使用者在本机重建，GitHub 不应保存它们。

## 4. 以后修改后怎么更新

```powershell
cd E:\Projects\xingtu-web-studio
git status --short
git add -A
git commit -m "说明本次改动"
git push mine feat/beauty-watermark:main
```

如果当时是把个人仓库作为 `origin` 推送的，把最后的 `mine` 换成 `origin`。不要在公开仓库提交原始用户照片、访问令牌、个人路径截图或大型虚拟环境；发布前可运行 `git ls-files`，确认列表只包含源码、配置、测试、模型、文档与精选证据图。

## 5. 上传前自检（可选，但推荐）

```powershell
# 依赖没有误入库
git ls-files | Select-String -Pattern '(^|/)(\.venv|node_modules|dist|__pycache__|\.pytest_cache|\.idea)(/|$)'
# 应没有任何输出

# 重新验证（需先安装测试依赖）
.\.venv\Scripts\python.exe -m pytest backend\tests -q
Set-Location frontend
npm run test:unit
npm run build
```

真实 Chrome E2E 需先启动前后端，再在 `frontend/` 运行 `npm run test:e2e`；步骤见根目录 README。
