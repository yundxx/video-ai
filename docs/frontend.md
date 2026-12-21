# 云剪 AI macOS 前端（首轮）

## 工程与运行

- 原生 UI：SwiftUI，最低 macOS 14；Swift Package Manager，无第三方依赖。
- 工程入口：`client/Sources/YunjianApp/YunjianApp.swift`（`@main` SwiftUI App）。
- 核心层：`client/Sources/YunjianCore/`，放置导航模型、API 配置与 URLSession APIClient；单元测试在 `client/Tests/YunjianCoreTests/`。
- 构建：在 `client/` 目录运行 `swift build`；测试：`swift test`；启动：`swift run YunjianApp`。
- `xcodebuild` 需要完整 Xcode。本机仅安装 Command Line Tools 时，使用 SwiftPM 命令完成同级验证。

## 桌面壳与视图

窗口由原生 SwiftUI 组合而成：左侧分组导航、本地 Mac 节点状态、页面标题和云端连接状态，内容区按功能切换。导航预留 14 个一级视图：工作台、任务、工作流、项目、素材库、剪辑台、字幕、配音、模板、渲染队列、本地 Agent、API 设置、通知、偏好设置。工作台、任务、工作流、剪辑台、Agent 与 API 设置已有首轮界面；其余视图是明确标注的接入占位。

任务和流程样例仅用于壳层展示，不代表后端状态。接入业务数据时，将 `DemoContent` 展示模型替换为 API 响应，并用真实任务状态驱动进度条和取消操作。

## API 服务层

`APIClient` 使用 Foundation `URLSession`，默认服务地址为 `http://127.0.0.1:8000`，默认产品 API 前缀为 `/api/v1`。两项配置可由 API 设置页编辑并保存到本机偏好设置。`GET /health` 位于 API 前缀外；界面中的“测试 /health”按钮会真实调用它。请求模型采用 `Encodable`；响应暂以 `JSONValue` 表示，待服务端 DTO/schema 固定后再替换为强类型 DTO。

当前首轮客户端按已实现路由提供以下方法：

| HTTP 路由 | APIClient 方法 | 说明 |
| --- | --- | --- |
| `GET /health` | `health()` | 服务可用性 |
| `GET /api/v1/projects` | `listProjects()` | 项目列表 |
| `POST /api/v1/projects` | `createProject(_:)` | 创建项目 |
| `GET /api/v1/projects/{project_id}` | `getProject(id:)` | 项目详情 |
| `POST /api/v1/projects/{project_id}/workflows` | `createProjectWorkflow(projectID:payload:)` | 在项目下创建工作流 |
| `GET /api/v1/projects/{project_id}/workflows` | `listProjectWorkflows(projectID:)` | 列出项目工作流 |
| `GET /api/v1/workflows/{workflow_id}` | `getWorkflow(id:)` | 工作流详情 |
| `POST /api/v1/workflows/{workflow_id}/tasks` | `createWorkflowTask(workflowID:payload:)` | 在工作流下创建任务 |
| `GET /api/v1/workflows/{workflow_id}/tasks` | `listWorkflowTasks(workflowID:)` | 列出工作流任务 |
| `GET /api/v1/tasks/{task_id}` | `getTask(id:)` | 任务详情 |
| `POST /api/v1/tasks/{task_id}/run` | `executeTask(id:)` | 运行任务 |
| `POST /api/v1/tasks/{task_id}/cancel` | `cancelTask(id:)` | 取消任务 |
| `GET /api/v1/integrations` | `listIntegrations()` | 集成目录/状态 |
| `GET /api/v1/architecture` | `architecture()` | 架构能力信息 |

客户端不调用尚未实现的全局 `GET/POST /workflows`、`GET/POST /tasks` 或项目/工作流 `PUT/DELETE`。工作流创建和任务创建使用项目/工作流嵌套路由；任务执行使用后端约定的 `/run`。

客户端任务创建使用 `TaskPayload`，字段为 `name`、`task_type`、`input_payload`、可选 `adapter` 和 `timeout_seconds`，与后端 `TaskCreate` 对齐；任务执行成功状态统一使用 `succeeded`，界面文案仍显示“已完成”。

`APIConfiguration` 会标准化 API 前缀两端的斜杠；资源 ID 作为单一路径段编码，避免 ID 内容改变路由层级。非 2xx 响应会抛出含状态码的 `APIClientError`。列表解码兼容数组直返和 `items`、`data`、`results` 等常见包装。

## 数据与调度边界

- 客户端默认云端优先；本地 Agent 显示为未连接的可选 Mac 辅助节点，不伪报在线能力。
- SQLite、SQLAlchemy/Alembic、local/S3 是服务端存储实现；客户端只面向 HTTP 资源。
- inline、Celery、Temporal 是服务端可选调度实现；客户端只消费工作流/任务状态与动作。
- API 令牌字段与认证流程尚未确定，首轮不持久化或发送凭据。未来若需存储认证材料，应通过 Keychain 独立接入。

## 后续接入

1. 与服务端确定请求/响应 DTO、错误格式、分页方式和认证方案，替换 `JSONValue` 的未定 schema 部分。
2. 接入项目和工作流数据源，按已实现嵌套路由读写；不要在客户端提前假定全局列表或 PUT/DELETE 路由。
3. 任务页接入工作流任务列表、详情、run、cancel，并加入加载、空态、失败和轮询/推送状态。
4. 定义本地 Agent 配对/心跳/用户选目录协议；云端任务在 Agent 离线时仍保持独立运行。
5. 将剪辑预览、时间线、素材访问和导出能力分层接入，不让 UI 绑定 Celery、Temporal 或特定存储后端。
