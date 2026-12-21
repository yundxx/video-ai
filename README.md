# 云剪 AI（CloudCut AI）

云端编排、原生 macOS 工作台、本地 Mac 辅助执行的智能短视频生产系统。当前已验收并推送 **M0 工程底座 + M1 工作区/素材/授权 + M1.1 素材版本/来源/流式体验**；**M2 已以 BLOCKED/WIP 检查点提交 `fe34016` 保存并推送 `origin/dev`，因第三方模型权重与高阶范围未完成，尚未最终验收，不进入 M3**。

## M2 进行中（IN PROGRESS / BLOCKED，非验收完成）

- 后端已实现并测试：`0005_m2_workflow` 11表强制 RLS；N01–N19 版本化工作流定义、四审核门禁、独立 PostgreSQL worker 租约/fencing/重试/取消、退回新不可变 revision、零金额预算授权、四 scope 版本授权硬门禁；真实 FFmpeg 草片/成片、多轨混音/ducking/淡入淡出、GIF/WebP/WAV/MP3 与批量 MP4 变体；Python 隔离节点、回环 HTTP、静态循环、有界 Map、输出条件与 on_failure 恢复分支；发布计划、不可变包、Dry-run 回执。
- **最终质量口径（撤销此前平替）**：自制脚本字幕、模板文案、启发式策略及 Apple AVSpeech/Vision 均不满足“开源社区验证并大量测试后使用”。默认 worker 已将 N03/N04/N06/N11/N19 直接 `StageBlocked`，当前准入第三方平替为0，不产出接受结果；历史 Apple/自制实现仅保留在提交历史/不可达旧分支，不得引用为可用能力。候选 sherpa-onnx + 官方开源模型等仍需权重、许可证、阈值和压力/质量测试，见 [准入政策](docs/20261221-M2开源平替准入政策与候选清单.md)。
- 原生 Swift：工作流启动/运行/N01–N19任务、任务中心、审核台、发布计划/包/Dry-run 回执、草稿可视画布（拖拽位置、门禁/重试、保存/发布）、成片下载 SHA 校验/NSSavePanel（已真实点击保存并归档校验副本）、草稿重开修复；已保存真实 GUI 截帧与导出 MP4 证据。
- 自动化状态：撤销准入后最新 M2 实跑 `5 passed, 10 skipped in 2.57s`；旧 Apple/自制平替测试被显式标记 `LEGACY_UNAPPROVED` 跳过，不再算通过。此前 `14 passed` 是已撤销口径的历史结果，不能作为当前门禁；其余阶段级端到端测试在准入开源适配通过前不可恢复为通过。
- 资源边界：不要求 VPN、不要求用户额外授权；onnxruntime/sherpa 运行时已安装但未用于推理，模型权重仍未就绪。完整高阶专业时间线、原生图新增节点/拖线、子流程引用、Map 并行、实时预览仍未完成，M2 不能最终验收、不进入 M3。

## 已完成：M1.1 素材版本 / VideoSource / 流式体验

- **不可变版本与版本级授权**：`workspace_asset_versions` 只 INSERT，触发器拒绝改删；新版本同 kind、保留旧快照/对象，新版本初始未授权，切回仍有效旧版恢复该版授权判断；现有素材/授权迁移 v1。
- **VideoSource**：独立多对多来源表记录确切素材版本、画面/配音/音乐/参考角色与顺序；原生来源弹窗可添加当前版本、上移下移、改角色、确认移除；移除来源不删素材/版本/授权。
- **真实上传体验**：单文件真实字节/百分比进度、取消（不写断点续传）；取消清理磁盘 multipart 临时体。原生真实上传512MB与1.5GB有效 WAV 完成，取消期间无新素材/临时残留。
- **鉴权 Range**：GET/HEAD 200/206/416、ETag、Content-Range；视频/音频 AVURLAsset 带短期 Bearer 原生流式读取，图片仍整文件 NSImage；实际验收后端多次206。
- **分页**：项目/视频/素材/来源每页20、加载更多、total/已加载数；素材页真实验收21条由20到21。
- **验收**：最终 `server/scripts/m11_verify.sh` 退出 0 / `M11_VERIFY_OK`；旧 SQLite 3、M0 44、M1 13、M1.1 7 passed；真实 XCTest 11/11；真实后端 Swift 联调含版本/授权/Range/进度/取消/来源/分页；10张原生 GUI 截帧。详见 [M1.1 验收报告](docs/20261221-M1.1验收报告.md)。

## 已完成：M1 工作区 / 素材 / 授权

- **项目与视频**：`/api/v1/workspace/*` 真实项目库、搜索/状态筛选、编辑、归档/恢复；视频创建在同一事务内建立唯一预算账户，`limit=min(租户默认,1000)`，归档/恢复不重置预算。
- **本地上传**：mp4/mov/m4v、mp3/wav/m4a、jpg/jpeg/png/webp；1MB 流式写盘、单文件上限 2GB、SHA-256、FFprobe 真实探测、同租户 blob 去重、鉴权内容下载；不接远程 URL。
- **RBAC**：Owner/Admin 全租户管理；Reviewer 读全租户并治理授权；Creator 只管自己项目及其视频/素材；Operator 只读。新 5 表全部 PostgreSQL FORCE RLS。
- **Rights & Consent**：授权归素材，scope/有效期/必填证据；`pending/active/expired/revoked` 计算状态；幂等撤销保留原记录，granted/revoked 事件只追加且数据库触发器拒改拒删。
- **原生客户端**：项目/视频新建编辑归档恢复、素材筛选/上传/重命名/归档恢复、图片 `NSImage` 与视频音频 AppKit AVKit 原生预览、授权登记/撤销、总览真实计数、设置页成员列表/改角色/移除；WKWebView 仍只承载一次粒子开屏。
- **验收**：最终 `server/scripts/m1_verify.sh` 退出 0 / `M1_VERIFY_OK`；旧 SQLite 3、M0 PG 44、M1 PG 13 passed；真实 XCTest 10/10；真实后端 Swift 联调 M0+M1 通过；14 张原生 GUI 截帧。详见 [M1 验收报告](docs/20261221-M1验收报告.md)。

## 已完成：M0

- **后端**（`server/`）：FastAPI + SQLAlchemy 2 + Alembic + PostgreSQL RLS + Redis。保留旧 `/api/v1` 兼容路由；新增多租户注册/登录/刷新轮换/邀请/租户切换、RBAC，以及单视频 **¥10.00（1000 分）硬上限**预算账户、费率版本、原子预留、结算/释放/不确定、不可变成本流水与 outbox。
- **客户端**（`client/`）：原生 SwiftUI macOS 14+，浅色白/淡蓝/天蓝十类导航；DTO/Repository/ViewModel、Keychain 会话、401 单次刷新重试、登录/租户选择/邀请接受、总览预算与系统状态实联。项目/素材/工作流/任务/审核/发布在 M0 是明确标记的后续里程碑状态，不是伪造演示数据。
- **粒子开屏**：WKWebView 只用于一次本地 Three.js 粒子开屏（深空尘埃 → 五旋臂星系 → 量子 AI 核心），约 7.8 秒自动进入原生工作台；无文字/按钮/卡片，可跳过、尊重 reduced-motion、异常直接进入。Three.js 固定 0.188.0，本地经典脚本包，无 CDN 依赖。
- **验收**：后端旧 3 tests + M0 44 tests 通过；7 个真实 XCTestCase 通过官方开源 runner 全部通过；Swift 构建、核心自检、真实后端联调、Chromium 与真实 WKWebView 开屏探针通过；原生 GUI 登录、十页点击、预算、错误重试、租户选择与邀请接受已由桌面 CUA 实测并留存截帧。详见 [M0 验收报告](docs/20261221-M0验收报告.md)。

## 本地运行（M0 + M1）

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
server/scripts/m1_verify.sh
server/scripts/m11_verify.sh
```

当前只有 CommandLineTools，Apple 自带 `swift test` 包装器找不到 XCTest SDK；真实 XCTest 用例由 `client/scripts/run_xctest_clt.sh` 使用 Apple 开源 `swift-corelibs-xctest` 构建并执行（M1.1 最终 `Executed 11 tests, 0 failures`）。另有 `YunjianCoreChecks` 无 XCTest 自检。`m11_verify.sh` 需要已运行的本地后端（`127.0.0.1:8000`）做最后真实联调；前端复验请重新运行 `build_app.sh` 后打开生成的 `.app`。

## 文档入口

- [文档索引](docs/README.md)
- [M0 实施计划与验收清单](docs/20261221-M0工程底座-需求计划与验收清单.md)
- [M0 验收报告](docs/20261221-M0验收报告.md)
- [M1 需求计划与验收清单](docs/20261221-M1工作区素材授权-需求计划与验收清单.md)
- [M1 验收报告](docs/20261221-M1验收报告.md)
- [M1.1 需求计划与验收清单](docs/20261221-M1.1素材版本来源分页-需求计划与验收清单.md)
- [M1.1 验收报告](docs/20261221-M1.1验收报告.md)
- [M2 需求计划与验收清单（进行中）](docs/20261221-M2工作流渲染编排与本地AI-需求计划与验收清单.md)
- [M2 阶段记录（阻塞，非最终验收）](docs/20261221-M2阶段记录-后端工作流与DryRun.md)
- [前后端开发计划](docs/20261221-前后端开发计划.md)
- [单视频 ¥10 硬上限预算设计](docs/20261221-预算控制设计-单视频10元硬上限.md)
- [DDD 领域设计](docs/20261221-ddd领域拆分与调用设计.md)
- [开发日志](docs/00-开发日志.md)

分支：`dev`；不修改 `main`。每阶段自测、记录证据后推送 `origin/dev`。

### 用户选定平替的最新状态

- 不再使用 Apple TTS/Vision 或自制模板/启发式作为可用平替。
- 已实现 DeepSeek 官方云 API 的 N04/N19 适配器并用本地假服务测试协议/缺密钥阻断；需在本机 worker 环境设置 `DEEPSEEK_API_KEY` 才能真实调用，密钥不入仓。
- 待实测/准入：sherpa-onnx 官方 ASR 与中文 VITS、Piper 中文 voice 对比、rembg/U²-Net + Real-ESRGAN/Waifu2x ncnn；本地不跑扩散，云端图像/视频等待用户提供接口文档。详见 [用户选定平替实施方案](docs/20261221-M2用户选定平替实施方案.md)。
