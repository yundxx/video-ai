# 开源集成与依赖冲突矩阵

## 核验结论

以下信息来自固定仓库快照、GitHub API 和指定源码文件的不同证据源。`license=null`/`NOASSERTION`/README 与 LICENSE 不一致时分字段记录；`archived=false` 只表示相应 API 快照状态，不代表活跃维护。`mdldm-maitian-publisher` 的 `archived=true` 是之前 API 快照值；本次当前状态未重新确认，须重新核验后再更新。

| 核心项目 | GitHub 语言 | API 许可证 | 状态 | 接入边界 |
| --- | --- | --- | --- | --- |
| `guozhi-video-breakdown` | Shell/Agent Skill | MIT（GitHub API 与固定源码快照） | `archived=false`（API 快照）；活跃维护不由此推断 | 独立命令适配器；输入视频 URI，输出拆解 JSON |
| `taishang-laojun` | Markdown/Python CLI | API Other/NOASSERTION；根 LICENSE/manifest 显示 CC BY-NC 4.0 | `archived=false`（API 快照） | HTTP 或 CLI 外部适配；许可差异待审批 |
| `VoxCPM2/VoxCPM` | Python | Apache-2.0（GitHub API 与固定源码快照） | `archived=false`（API 快照）；活跃维护不由此推断 | 独立模型服务；音频通过 URI 或对象存储交接 |
| `digital-human-workbench` | Go/MyGo 桌面端 | API `null`；未发现 LICENSE | `archived=false`（API 快照） | 外部服务/进程适配；未过许可闸门不复制源码 |
| `LongCat-Video-Avatar/LongCat-Video` | Python/Torch | 根 LICENSE MIT；API metadata 部分受限 | 当前归档/活跃状态未独立确认 | 独立推理服务；模型权重和 GPU 依赖单独隔离 |
| `ClipForge` | TypeScript/Next.js/Electron | AGPL-3.0（固定 SHA 的 LICENSE） | `archived=false`（API 快照） | 独立服务边界属部署设计；AGPL 义务仍须审查 |
| `SeeCut` | Skill/Node/Python CLI | API license `null`；`main` 分支 LICENSE 路径记录 PolyForm Noncommercial 1.0.0，HEAD 未固定 | 最新 HEAD/归档状态未确认 | 仅本地技术审计；商业集成 pending，固定 SHA/Licence Digest 待复核 |
| `mdldm-maitian` | Node CLI/daemon/loopback panel | 固定 SHA 根 LICENSE 与 package 声明 MIT；API 元数据受限 | archived 状态未独立确认 | 本地发布管理 adapter；平台凭据保持本机/secret_ref 边界 |
| `mdldm-maitian-publisher` | Manifest V3 Chrome extension | 固定 SHA 根 LICENSE Apache-2.0；README 另有 MIT 表述 | 旧 API 快照 `archived=true`；当前状态待复核 | 冻结/只读适配评估；记录来源快照，不称本次复核状态已确认 |

## 运行时依赖隔离

| 组件 | 版本基线 | 默认 profile | 边界 | 主要冲突与处理 |
| --- | --- | --- | --- | --- |
| FastAPI + Starlette + Uvicorn | FastAPI 0.115、Uvicorn 0.30 | `web` | API 进程 | 与 Pydantic v2 配套；所有 HTTP 依赖只留在 web profile |
| Pydantic / pydantic-settings | 2.x | `web` | 配置和 schema | 禁止 Pydantic v1/v2 混装；扩展包要单独验证 |
| SQLAlchemy + Alembic | 2.x / 1.13+ | `data` | DB 进程 | 使用 SQLAlchemy 2 API；迁移脚本不可依赖 worker-only 包 |
| SQLite / PostgreSQL 驱动 | sqlite 本地；psycopg 生产 | `data` | 数据库连接 | 本地 SQLite 只做开发；生产通过 DATABASE_URL 切换 |
| Redis + redis-py | 7.x / 5.x | `queue` | broker/cache 进程 | Redis 只承载队列和缓存；不把业务状态和任务日志只放 Redis |
| Celery | 5.x | `celery` | worker 进程 | 与 API 进程分开安装；固定 kombu/billiard 版本并做 broker 兼容测试 |
| Temporal Python SDK | 1.x | `temporal` | worker 进程 | 与 Celery 二选一；同一任务不同时注册两套 worker |
| boto3 / MinIO SDK | boto3 1.x 或 minio 7.x | `s3` | 尚未实现 | ObjectStorageAdapter 的预留扩展位；启用时显式失败，不回退到 local |
| FFmpeg / PyAV | 系统 FFmpeg、按需 PyAV | `render` | 本地执行进程 | FFmpeg 子进程限定在 ClipForge/SeeCut adapter；API 不导入媒体编解码库 |
| 模型运行时（PyTorch、CUDA） | 按项目锁定 | `model-*` | 模型服务进程 | 每个模型单独镜像和 CUDA 约束；不与 API venv 合并 |

推荐的 profile 目录规划：`web`、`data`、`queue-celery`、`queue-temporal`、`s3`、`render`、`model-voxcpm`、`model-longcat`。当前 `s3` 只是设计预留；构建/部署清单须跳过它，直到实际 adapter、凭据校验与契约测试完成。部署时只安装实际 profile，避免 CUDA、FFmpeg、Celery 与 API 依赖在同一环境中产生版本冲突。

## 许可证闸门

1. 锁定仓库 URL、commit、GitHub API 快照日期、语言和许可证字段。
2. 对 `null`、`NOASSERTION`、`Other` 仓库，由人工确认根目录和依赖树许可证并记录结论。
3. `ClipForge` 的 AGPL-3.0 版本部署为独立服务，服务边界、源码提供方式和网络调用方式在发布前通过许可证审查。
4. archived 仓库只允许冻结依赖和只读调用，禁止把新功能继续写入其源码。
5. 所有适配器通过统一协议传递 JSON、URI、对象 key、执行 ID；仓库之间不共享内部 Python/Node/Go/C 类型。

## 失败、重试和降级

- 适配器调用必须携带 `execution_id`、`task_id`、`attempt` 和 `timeout_seconds`。
- 连接失败、5xx、可重试模型错误使用指数退避，最多 `YC_MAX_RETRIES` 次；参数校验和许可证闸门失败直接终止。
- 超时由 worker 强制取消，API 只保存 `failed` 与错误上下文。
- 本地默认 inline 适配器和 local storage 用于开发闭环；Celery/Temporal 未安装或 S3 未实现时返回明确失败状态，不得静默替换成 inline/local；降级策略必须由部署方显式选择。
- 所有失败写入 `task_logs`，成本和外部调用写入 `cost_records`，便于后续数据回流和策略优化。
