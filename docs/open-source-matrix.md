# 开源集成与依赖冲突矩阵

## 核验结论

以下信息来自本轮 GitHub API 核查结果。`license=null` 或 SPDX `NOASSERTION` 只表示 API 没有可直接采信的许可证结论，接入前须人工核验仓库、子目录、模型权重和依赖许可证。此类项目只做外部适配，不复制源码。`mdldm-maitian-publisher` 已标记 `archived=true`，只允许冻结版本的只读适配和替代方案评估。

| 核心项目 | GitHub 语言 | API 许可证 | 状态 | 接入边界 |
| --- | --- | --- | --- | --- |
| `guozhi-video-breakdown` | Shell | MIT | active（以核验快照为准） | 独立命令适配器；输入视频 URI，输出拆解 JSON |
| `taishang-laojun` | Markdown | Other / SPDX `NOASSERTION` | 人工核验 | HTTP 或 CLI 外部适配；许可证闸门通过前不复制源码 |
| `VoxCPM2/VoxCPM` | Python | Apache-2.0 | active（以核验快照为准） | 独立模型服务；音频通过 URI 或对象存储交接 |
| `digital-human-workbench` | Go | `null` | 人工核验 | 外部服务适配；不引入其 Go 源码或模块 |
| `LongCat-Video-Avatar/LongCat-Video` | Python | MIT | active（以核验快照为准） | 独立推理服务；模型权重和 GPU 依赖单独隔离 |
| `ClipForge` | TypeScript | AGPL-3.0 | active（以核验快照为准） | 独立服务边界；经许可证闸门后才允许部署和网络集成 |
| `SeeCut` | JavaScript | `null` | 人工核验 | 外部适配；只传递素材清单和渲染结果 |
| `mdldm-maitian` | C | MIT | active（以核验快照为准） | 发布管理适配器；平台凭据在 accounts/secret_ref 中隔离 |
| `mdldm-maitian-publisher` | JavaScript | Apache-2.0 | archived=true | 冻结版本只读适配；安排替代实现和迁移窗口 |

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

推荐 profile 目录：`web`、`data`、`queue-celery`、`queue-temporal`、`s3`、`render`、`model-voxcpm`、`model-longcat`。部署时只安装实际 profile，避免 CUDA、FFmpeg、Celery 与 API 依赖在同一环境中产生版本冲突。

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
