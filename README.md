# 云剪 AI（CloudCut AI）

云端优先、本地 Mac 辅助的智能短视频生产与运营系统。参考架构原件保存在 [`docs/reference/architecture-reference.html`](docs/reference/architecture-reference.html)。当前仓库首轮交付以可运行的后端契约和 macOS 客户端壳为目标，所有第三方能力通过适配器接入，不直接把多个仓库源码揉成一个进程。

## 当前工程

- `server/`：FastAPI + SQLAlchemy 的项目、工作流、任务 API；本地开发使用 SQLite、inline executor 和本地对象目录。
- `client/`：Swift Package Manager 的 macOS 14+ SwiftUI 客户端核心与界面壳；默认连接 `http://127.0.0.1:8000/api/v1`。
- `docs/open-source-matrix.md`：架构图中 9 个候选项目的职责、许可证、部署方式、适配边界和冲突隔离矩阵。
- `docs/correction-report.md`：需求偏差与架构纠正记录。
- `docs/acceptance-report.md`：独立验收证据与剩余问题。

## 参考图基线

系统包含 7 层：访问层、应用接入层、核心控制层、AI 生产服务层、模型与算力层、数据与基础设施层、本地执行层；工作流使用 N01—N19 稳定阶段 ID；核心业务表为 18 张：`users`、`projects`、`videos`、`analyses`、`assets`、`video_assets`、`scripts`、`renders`、`authorizations`、`workflows`、`tasks`、`reviews`、`accounts`、`execution_nodes`、`task_logs`、`cost_records`、`publish_jobs`、`metrics`。

## 多维组合和冲突隔离原则

1. 以业务能力和稳定 Schema 组合，而不是以仓库代码互相 import：拆解输出 `Analysis JSON`，文案输出版本化 `Script JSON`，TTS 输出音频对象，生产器输出毛片，剪辑器输出工程与成片，发布器只接受已审核的发布包。
2. 以运行时隔离解决语言和依赖冲突：Python 模型服务、Go/桌面工作台、TypeScript/JavaScript 剪辑或浏览器执行器分别作为外部服务、独立进程或本地 Agent；后端只依赖 adapter protocol。
3. 以许可证和维护状态隔离采购风险：MIT/Apache 项目可进入候选依赖清单仍需固定版本审查；AGPL、NOASSERTION、缺少 LICENSE 或 archived 项目默认标为 `pending`，不进入默认构建；只允许在闸门通过后选择独立服务或受控依赖方式。
4. 以任务状态、输入版本、幂等键和超时/重试/降级策略隔离并发冲突：`workflow_run_id + stage_key + input_revision` 作为运行身份，云端控制任务租约，Mac Agent 只领取短期授权任务并回传带版本的回执。
5. 以资源边界隔离资产：媒体文件进 OSS/S3 适配器，业务元数据进 PostgreSQL/SQLite，缓存与限流进 Redis；服务之间传对象 ID、签名 URL 和校验和，不跨模块复制大文件或长期密钥。

## 本地运行

后端：

```bash
cd server
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
cp .env.example .env
.venv/bin/uvicorn app.main:app --reload --port 8000
```

打开 `http://127.0.0.1:8000/docs` 查看 OpenAPI；健康检查为 `http://127.0.0.1:8000/health`。

macOS 客户端：

```bash
cd client
swift build
swift test
```

## Git

本地 `main` 已绑定 `git@github.com:yundxx/video-ai.git`。远端初始提交是 MIT LICENSE；当前工作区的新增工程会先在本地提交保留。若本机 GitHub SSH 公钥尚未加入该账号，推送仍需先完成账号侧公钥配置。
