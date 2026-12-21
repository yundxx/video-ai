# 云剪 AI（CloudCut AI）

云端编排、原生 macOS 工作台、本地 Mac 辅助执行的智能短视频生产系统。当前已完成 **M0 工程底座**；项目/素材、真实工作流与成片属于后续里程碑，未提前宣称完成。

## 已完成：M0

- **后端**（`server/`）：FastAPI + SQLAlchemy 2 + Alembic + PostgreSQL RLS + Redis。保留旧 `/api/v1` 兼容路由；新增多租户注册/登录/刷新轮换/邀请/租户切换、RBAC，以及单视频 **¥10.00（1000 分）硬上限**预算账户、费率版本、原子预留、结算/释放/不确定、不可变成本流水与 outbox。
- **客户端**（`client/`）：原生 SwiftUI macOS 14+，浅色白/淡蓝/天蓝十类导航；DTO/Repository/ViewModel、Keychain 会话、401 单次刷新重试、登录/租户选择/邀请接受、总览预算与系统状态实联。项目/素材/工作流/任务/审核/发布在 M0 是明确标记的后续里程碑状态，不是伪造演示数据。
- **粒子开屏**：WKWebView 只用于一次本地 Three.js 粒子开屏（深空尘埃 → 五旋臂星系 → 量子 AI 核心），约 7.8 秒自动进入原生工作台；无文字/按钮/卡片，可跳过、尊重 reduced-motion、异常直接进入。Three.js 固定 0.188.0，本地经典脚本包，无 CDN 依赖。
- **验收**：后端旧 3 tests + M0 44 tests 通过；7 个真实 XCTestCase 通过官方开源 runner 全部通过；Swift 构建、核心自检、真实后端联调、Chromium 与真实 WKWebView 开屏探针通过；原生 GUI 登录、十页点击、预算、错误重试、租户选择与邀请接受已由桌面 CUA 实测并留存截帧。详见 [M0 验收报告](docs/20261221-M0验收报告.md)。

## 本地运行（M0）

工具链已安装在仓库忽略目录 `.tools/`（PostgreSQL 16、Redis 7、FFmpeg 9、Chrome for Testing）。在新机器上需按 M0 报告重新安装这些开源工具到同一路径。

```bash
# 1. 服务、数据库与应用角色；首次会生成被忽略的 server/.env（含随机密钥/管理员密码）
server/scripts/dev_infra.sh bootstrap

# 2. 数据库迁移与首个管理员初始化（幂等）
(cd server && .venv/bin/alembic upgrade head)
(cd server && .venv/bin/python -m app.platform.bootstrap_admin)

# 3. 启动后端
(cd server && .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000)

# 4. 另开终端：构建/启动原生 App
client/scripts/build_app.sh 2>/dev/null
open "client/.build/arm64-apple-macosx/debug/CloudCut AI.app"
```

- 管理员登录邮箱与密码仅保存在本机 `server/.env`（不入库、不写日志）；备份/修改由用户本人操作。
- API 文档：`http://127.0.0.1:8000/docs`；健康检查：`http://127.0.0.1:8000/health`。
- 不提交 API Key。DashScope/MiniMax Key 由用户在 M3 前自行写入本地 `server/.env` 或环境变量，`.env.example` 只提供空占位。

## 复验

```bash
server/scripts/m0_verify.sh
```

当前只有 CommandLineTools，Apple 自带 `swift test` 包装器找不到 XCTest SDK；真实 XCTest 用例由 `client/scripts/run_xctest_clt.sh` 使用 Apple 开源 `swift-corelibs-xctest` 构建并执行（`Executed 7 tests, 0 failures`）。另有 `YunjianCoreChecks` 无 XCTest 自检。

## 文档入口

- [文档索引](docs/README.md)
- [M0 实施计划与验收清单](docs/20261221-M0工程底座-需求计划与验收清单.md)
- [M0 验收报告](docs/20261221-M0验收报告.md)
- [前后端开发计划](docs/20261221-前后端开发计划.md)
- [单视频 ¥10 硬上限预算设计](docs/20261221-预算控制设计-单视频10元硬上限.md)
- [DDD 领域设计](docs/20261221-ddd领域拆分与调用设计.md)
- [开发日志](docs/00-开发日志.md)

分支：`dev`；不修改 `main`。每阶段自测、记录证据后推送 `origin/dev`。
