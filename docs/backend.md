# 云剪 AI 后端契约

## 1. 启动与配置

```bash
cd server
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
cp .env.example .env
.venv/bin/alembic upgrade head
.venv/bin/uvicorn app.main:app --reload --port 8000
```

开发配置默认使用 SQLite、`inline` 执行器和本地对象存储，启动不依赖 Redis、Celery、Temporal 或 S3。生产环境通过 `YC_DATABASE_URL`、`YC_EXECUTION_BACKEND` 和 `YC_OBJECT_STORAGE_BACKEND` 切换实现。OpenAPI 位于 `/docs`，根健康检查为 `GET /health`，版本 API 健康检查为 `GET /api/v1/health`。

## 2. 模块边界

| 模块 | 职责 |
| --- | --- |
| `app/api` | HTTP 输入校验、资源定位、状态码和响应模型 |
| `app/models.py` | 18 张核心业务表的 SQLAlchemy 2 模型 |
| `app/services/task_runner.py` | 任务状态机、重试、超时参数传递、日志记录 |
| `app/adapters/protocols.py` | 执行器、对象存储、事件总线的稳定协议 |
| `app/adapters/registry.py` | 根据配置选择实现，隔离可选组件 |
| `app/adapters/inline.py` | 本地可运行的同步执行实现；Celery/Temporal 目前返回清晰的未安装结果 |
| `app/adapters/storage.py` | 当前仅实现本地文件对象存储；S3 协议有扩展位，但具体适配器尚未实现，选择 S3 会显式报错 |
| `app/architecture.py` | 九个核心项目、七层架构、十九阶段的单一元数据来源 |
| `alembic` | 数据库迁移入口；应用启动仍执行 `create_all`，方便空库体验 |

九个开源项目通过适配器接入，不把一个仓库的源码直接嵌入另一个仓库。每个适配器只暴露稳定输入输出、版本信息和健康状态；源码、模型权重、运行时依赖和许可证边界保持在项目自身服务或进程内。

## 3. 架构元数据

### 九个核心项目

| 项目 | 所属层 | 后端职责 |
| --- | --- | --- |
| `guozhi-video-breakdown` | AI生产服务层 | 视频理解、镜头拆解与结构化分析 |
| `taishang-laojun` | AI生产服务层 | AI 文案（选题/改写/合规） |
| `VoxCPM2/VoxCPM` | 模型与算力层 | 语音生成与声音能力 |
| `digital-human-workbench` | AI生产服务层 | 数字人工作台与多分镜生产 |
| `LongCat-Video-Avatar/LongCat-Video` | 模型与算力层 | 视频与数字人生成模型 |
| `ClipForge` | AI生产服务层 | 产品视频（商品图→卖点/分镜/毛片） |
| `SeeCut` | AI生产服务层 | 智能精剪与成片处理 |
| `mdldm-maitian` | 核心控制层 | 麦田发布管理（多平台/排期/数据） |
| `mdldm-maitian-publisher` | 本地执行层 | Chrome 发布执行引擎；上游仓库已归档，接入方式须通过许可证和维护性审核 |

这些项目是外部适配器目标，不是相互复制源码的模块。无许可证项目只通过进程、HTTP 或命令行边界调用，并在许可证人工核验完成前禁止源码合并。AGPL 项目保持独立服务边界并经过许可证闸门，详见 `docs/open-source-matrix.md`。

### 七层

访问层、应用接入层、核心控制层、AI生产服务层、模型与算力层、数据与基础设施、本地执行层。

### 十九阶段

| 阶段 | 名称 | 默认层 |
| --- | --- | --- |
| N01 | 用户输入 | 访问层 |
| N02 | 链接解析 | 应用接入层 |
| N03 | 视频拆解 | AI生产服务层 |
| N04 | 文案生成 | AI生产服务层 |
| N05 | 脚本审核 | 核心控制层 |
| N06 | 音频生成 | AI生产服务层 |
| N07 | 素材准备 | 数据与基础设施 |
| N08 | 场景路由 | 核心控制层 |
| N09 | 毛片生成 | 模型与算力层 |
| N10 | 毛片质检 | 核心控制层 |
| N11 | 智能精剪 | AI生产服务层 |
| N12 | 视频渲染 | 本地执行层 |
| N13 | 成片质检 | 核心控制层 |
| N14 | OSS归档 | 数据与基础设施 |
| N15 | 人工审片 | 应用接入层 |
| N16 | 发布排期 | 应用接入层 |
| N17 | 发布确认 | 核心控制层 |
| N18 | 数据回流 | 数据与基础设施 |
| N19 | 策略优化 | 核心控制层 |

`GET /api/v1/architecture` 返回同一份机器可读清单，前端可直接用于阶段选择和流程展示。

## 4. API 最小闭环

### 创建项目

```http
POST /api/v1/projects
Content-Type: application/json

{"name":"demo","description":"local proof"}
```

### 项目和工作流 CRUD

`projects` 与 `workflows` 均支持 `POST`、`GET`（单个和列表）、`PUT`、`PATCH`、`DELETE`。更新请求只提交需要变更的字段即可；删除项目会清理其工作流、任务和任务日志，删除工作流会清理其任务和任务日志。

```http
PATCH /api/v1/projects/{project_id}
{"description":"updated"}

PUT /api/v1/workflows/{workflow_id}
{"name":"N03 breakdown v2","stage_code":"N03","config":{}}

DELETE /api/v1/workflows/{workflow_id}
```


```http
POST /api/v1/projects/{project_id}/workflows
{"name":"N03 breakdown","stage_code":"N03","config":{}}

POST /api/v1/workflows/{workflow_id}/tasks
{"name":"parse source","task_type":"video.breakdown","input_payload":{"uri":"s3://bucket/input.mp4"}}
```

### 执行和取消

`POST /api/v1/tasks/{task_id}/run` 进入 `running`，调用任务适配器，然后落为 `succeeded` 或 `failed`，同时写入 `task_logs`。`POST /api/v1/tasks/{task_id}/cancel` 将未完成任务标记为 `cancelled`。

## 5. 任务可靠性

- **重试**：每次执行最多 `YC_MAX_RETRIES + 1` 次，默认三次；每次尝试递增 `tasks.attempts` 并写入 `task_logs`。实际生产队列应把同样的 attempt 传入 Celery 或 Temporal 的 retry policy。
- **超时**：任务的 `timeout_seconds` 默认取 `YC_DEFAULT_TIMEOUT_SECONDS`，并随 `ExecutionRequest` 传给适配器。队列适配器必须在 worker 侧强制执行；本地 inline 任务要求实现方在替换时补上硬超时。
- **降级**：默认 `inline` 适合本地开发；选择 `celery` 或 `temporal` 但未安装对应 extra 时，任务会明确失败并保留错误，不伪装成功。部署可以在适配器层实现人工批准后的 inline 降级。
- **幂等**：外部适配器使用 `execution_id` 作为幂等键；任务执行结果写入同一任务记录，调用方按任务 ID 查询。
- **数据库**：SQLite 用于本地体验，生产使用 PostgreSQL URL；所有表由 SQLAlchemy/Alembic 管理。
- **对象存储**：开发使用 local adapter；生产将 `ObjectStorageAdapter` 绑定到 S3 兼容实现，并通过 key 约束避免路径逃逸。

## 6. 18 张表

`users`、`projects`、`videos`、`analyses`、`assets`、`video_assets`、`scripts`、`renders`、`authorizations`、`workflows`、`tasks`、`reviews`、`accounts`、`execution_nodes`、`task_logs`、`cost_records`、`publish_jobs`、`metrics`。
