# 云剪 AI 架构纠正报告

## 审阅范围与证据

审阅依据为[仓库内参考架构 HTML](reference/architecture-reference.html)，并核对当前后端与桌面 client 产物。后端已有 `models.py`、`schemas.py`、`architecture.py`、`main.py`、`api/routes.py`、适配器和 `services/task_runner.py`。Alembic 的 `server/alembic.ini` 已存在，根目录未放置副本；`server/alembic/env.py` 与 `server/alembic/versions/0001_initial.py` 也已落盘。client 已有 Swift Package、SwiftUI app、`AppModels.swift`、`APIClient.swift` 和模型单元测试。`server/tests/test_app.py` 已覆盖最小闭环并通过；当前仍缺少前后端真实 HTTP DTO 契约测试、Agent 租约测试和生产 profile 测试。

本报告只记录纠正建议，没有改动前后端代码。许可证与仓库状态按主 agent 转来的 GitHub API 核查结果记录。仓库元数据可作为审查输入，最终集成批准仍须检查固定提交中的许可证文件、依赖许可证和实际部署方式。

## 结论摘要

1. 架构图的九个项目、七层和 18 张表可作为命名基线。项目职责到部署层的映射应统一，仓库名、产品能力名、服务适配器和许可证状态需要分列。
2. 仓库公开可见或带有许可证标签，不代表可直接集成。Taishang 的 Other/NOASSERTION、digital-human-workbench 与 SeeCut 缺少 license，均须先过许可证闸门。ClipForge 的 AGPL-3.0 和 publisher 已归档状态须作为集成决策输入。
3. 当前后端设置默认采用本地 SQLite、内联任务和本地文件存储，与图中“云端优先、OSS 统一资产管理、本地辅助执行”存在默认值偏差。
4. `models.py` 已存在并声明了 18 个表，`db.py` 可导入模型。剩余问题是 Alembic 配置与启动迁移链尚未闭合，`main.py` 仍在 lifespan 中执行 `create_all`。
5. 图中 18 表只有实体和少量关系提示，当前 ORM 仍缺少并发工作流、阶段/执行设备关联、版本审核、权限隔离和发布幂等所需字段。`Task` 没有 `stage_key` 或 `execution_node_id`，阶段码目前挂在 `Workflow`。
6. 状态图把生产进度、审核意见、人工发布确认和发布回执混在单一线性状态中。后端与 client 的任务状态用词也有差别，建议将工作流运行、阶段任务、审核记录和发布任务分别定义状态机。
7. 云端任务与 Mac 执行端之间缺少任务租约、重试幂等、并发冲突隔离和版本校验约定。当前有同步任务执行与取消 API，但没有远端 Agent 领取、续租和回执接口。

## 架构基线

### 九个核心项目及建议归属

| 规范项目名 | 参考图职责 | 建议技术层 | GitHub API 元数据 | 纠正点 |
|---|---|---|---|---|
| `guozhi-video-breakdown` | 对标视频解析、结构拆解 | AI 生产服务 | MIT，Shell | 图中部署标为适配待验证。将其视为可替换解析适配器，接口、资源和许可证审查通过后才纳入生产链。 |
| `taishang-laojun` | 选题、文案改写与脚本生成 | AI 生产服务 | Other，NOASSERTION | 标为云端 Agent 适配。许可证信息不明确，先过闸门。定义脚本 JSON、版本和审核输入输出，不把仓库本身等同于已上线服务。 |
| `VoxCPM2`，仓库 `VoxCPM` | 音色合成和口播音频 | AI 生产服务调用模型算力层 | Apache-2.0，Python | 统一产品显示名和仓库标识。云端 TTS 与自部署 GPU 是两种实现配置，应由路由选择，不合并成一个未区分的服务。 |
| `digital-human-workbench` | 云端数字人及多分镜生成 | AI 生产服务 | 无 license，Go | 无许可证文件状态下不得作为直接依赖、镜像或再分发组件集成。若拟调用其托管服务，须另核对服务条款并通过外部服务契约审查。 |
| `LongCat-Video-Avatar` | 自部署数字人和唇形同步 | 模型算力层，由 AI 生产服务调用 | MIT，Python | 仓库 URL 标识为 `LongCat-Video`，项目能力名与仓库名应并列存储。按需 GPU 和模型依赖应列为可选部署。 |
| `ClipForge` | 商品视频和分镜生产 | AI 生产服务 | AGPL-3.0，TypeScript | AGPL-3.0 需经过合规闸门，评估修改、网络服务、分发和依赖方式对系统的影响。未完成评估前，不得作为生产直接依赖。 |
| `SeeCut` | 视频理解、智能精剪和渲染 | AI 生产服务，具体执行位置由适配器决定 | 无 license，JavaScript | 无许可证文件状态下不得直接集成其代码。云端兼容性待验证，Mac 是兜底路径。需区分自行实现的兼容适配器与复用其仓库代码。 |
| `mdldm-maitian` | 多平台发布管理、账号、排期和数据 | 核心控制层与发布管理服务 | MIT，C | 云端负责计划、任务和状态。平台交互动作需交给本地发布引擎，第三方接口可用性需单独确认。 |
| `mdldm-maitian-publisher` | Chrome 发布执行 | 本地执行层 | Apache-2.0，JavaScript，Archived | 已归档，需评估维护、浏览器版本和平台变化风险，并固定可复现版本。许可证通过不能代替维护性审查。 |

仓库项目是待集成能力来源，架构服务是系统内的稳定接口，两者不要使用同一字段表达。建议清单至少分设 `project_key`、`repository_url`、`capability_name`、`adapter_name`、`deployment_mode`、`license_status`、`maintenance_status`、`verification_status`。上表中的层级表示职责归属，不代表项目已集成或已经验证。编程语言是元数据，不得据此推断服务形态、接口兼容或部署成熟度。

### 强制许可证闸门

每个仓库在加入依赖清单、复制代码、构建镜像、发布产品或形成托管服务前，必须完成许可证审查并留存记录。闸门至少检查以下内容。

1. 固定到 commit 或发布版本，读取该版本中的 `LICENSE`、SPDX 标识、版权声明和附加条款。
2. 检查直接与传递依赖的许可证，确认模型权重、训练数据、字体、媒体资源和生成资产是否另有条款。
3. 记录集成方式，包括独立进程、容器、服务调用、代码复制或修改，以及是否向用户分发。
4. 评估义务与系统部署方式的匹配，并明确归属人、审批人、证据链接和复查日期。
5. 闸门状态只能为 `approved`、`approved_with_conditions`、`blocked` 或 `pending`。`pending` 和 `blocked` 项不得进入生产构建或发行物。

当前重点为 Taishang 的 Other/NOASSERTION、digital-human-workbench 和 SeeCut 的无 license 状态、ClipForge 的 AGPL-3.0，以及 publisher 的 Archived 状态。对于无许可证文件的项目，不能仅凭代码可下载、仓库公开或 GitHub API 存在仓库就认定可复用。服务调用也需单独确认服务提供方授权和数据处理条款，不能以源码许可代替外部服务契约。

### 外部服务契约闸门

对千问、MiniMax、云端 TTS、模型 API、媒体平台和任何托管型数字人服务，建立版本化 provider contract。契约至少明确 API 版本、身份认证、请求与响应 Schema、超时与重试、速率限制、幂等语义、计价单位、SLA 或可用性预期、数据区域、输入留存与删除、内容审核责任、输出使用权、故障码、供应商变更通知和退出迁移方案。服务密钥由后端密钥管理，不写入前端或普通业务表。每个适配器须有契约测试、脱敏日志规则和可切换的供应商配置。

### 七层规范名称

统一使用以下七个规范层名，不附加“层”字，图中展示标题可扩展，但需映射到相同 `layer_id`。

1. 访问
2. 应用接入
3. 核心控制
4. AI生产服务
5. 模型算力
6. 数据基础设施
7. 本地执行

参考 HTML 第 1301—1390 行基本覆盖七层，但有“模型与算力层”“数据与基础设施”“用户访问层”等变体。`server/app/architecture.py` 仍使用“AI生产服务层”“模型与算力层”“数据与基础设施”等不同标签，第 959—974 行的视图摘要也漏掉应用接入层。应统一七个规范值，并修正视图摘要及项目职责映射。

### N01—N19 阶段名称

以任务给定的短名称作为规范名称。图中的详细名称保留作解释字段，禁止将其当成第二套阶段 ID。

| ID | 规范阶段 | 图中较长显示名 |
|---|---|---|
| N01 | 用户输入 | 用户输入 |
| N02 | 链接解析 | 链接解析 |
| N03 | 拆解 | 视频拆解 |
| N04 | 文案 | 文案生成 |
| N05 | 审核 | 脚本审核 |
| N06 | 音频 | 音频生成 |
| N07 | 素材 | 素材准备 |
| N08 | 路由 | 场景路由 |
| N09 | 毛片 | 毛片生成 |
| N10 | 质检 | 毛片质检 |
| N11 | 精剪 | 智能精剪 |
| N12 | 渲染 | 视频渲染 |
| N13 | 质检 | 成片质检 |
| N14 | 归档 | OSS 归档 |
| N15 | 审片 | 人工审片 |
| N16 | 排期 | 发布排期 |
| N17 | 确认 | 发布确认 |
| N18 | 回流 | 数据回流 |
| N19 | 优化 | 策略优化 |

由于 N10 与 N13 都叫“质检”，数据库和 API 中不能只用显示名作为标识。统一使用 `stage_key`，例如 `N10_RAW_QC`、`N13_FINAL_QC`。节点清单和边关系应使用 ID，展示名可本地化或调整。

图中第 1735—1771 行将 N05 后素材准备并行、音频接入路由，方向合理，但缺少输入就绪条件和分支收敛规则。建议规定 N08 的必需输入是 N06 音频结果和 N07 素材清单，两者任一失败时进入可重试或人工补齐分支，不能让后续 N09 读取半成品数据。

## 发现与可执行纠正

### C01 项目名、能力名和仓库名混用

**证据与状态** 参考 HTML 第 875—957 行定义仓库清单，第 1857—1904 行展示项目关系。VoxCPM2 显示名指向 VoxCPM 仓库，LongCat-Video-Avatar 能力名指向 LongCat-Video 仓库。初始实现把数字人生产、麦田发布管理和本地 Chrome 执行都放在应用接入层；后续已修正为 `digital-human-workbench`→AI 生产服务层、`mdldm-maitian`→核心控制层、`mdldm-maitian-publisher`→本地执行层，并由 pytest 回归断言。S3 目前仍未实现，注册器已改成明确失败、不再静默回退 local。

**纠正** 建立单一项目注册清单。每个项目条目明确仓库、系统内适配器、输入输出 Schema、运行位置、验证状态、固定版本、许可证闸门状态和故障替代路径。将数字人工作台归入 AI 生产服务，将麦田发布管理归入核心控制，将 publisher 归入本地执行。所有视图从该清单引用，禁止各图单独维护拼写和职责。

### C02 七层视图与配置默认值不一致

**证据** 参考 HTML 第 1301—1390 行表达七层和 OSS，第 959—974 行的架构描述漏掉应用接入层。`server/app/architecture.py` 的 `LAYERS` 使用变体名称，`CORE_PROJECTS` 对数字人、麦田管理和 publisher 的职责映射也偏离基线。`server/app/config.py` 第 14—18 行默认 SQLite、inline 执行、本地对象存储。

**纠正** 将环境配置分成明确 profile。开发 profile 可使用 SQLite、本地对象存储和 inline executor。生产 profile 应要求 PostgreSQL、阿里云 OSS 或经验证的 S3 兼容实现，以及明确的云端工作流执行器。服务启动时校验云端必填配置，不能静默沿用本地默认值。`execution_backend` 与“执行位置”应分开建模，inline、Celery、Temporal 是调度实现选择，Mac Agent 是远端执行能力。

### C03 数据库初始化与 Alembic 链路尚未闭合

**证据** `server/app/models.py` 已声明架构图中的 18 张表，`server/app/db.py` 第 26—30 行导入该模块后调用 `create_all`。`server/alembic/env.py` 与 `server/alembic/versions/0001_initial.py` 已落盘，但工作区根目录没有 `alembic.ini`。初始 revision 仍以 `Base.metadata.create_all/drop_all` 实现，`server/app/main.py` 第 13—16 行也在应用 lifespan 中自动调用 `init_db()`，因此当前启动路径并未以显式 migration 作为唯一 schema 管理入口。

**纠正** 补齐 Alembic 可重复调用配置与启动部署命令，明确由 migration 管理生产 schema，避免服务启动时绕过 revision 执行 `create_all`。将初始 revision 写成可审阅、可升级和可回滚的 schema 变更，并测试空库升级和版本升级。另将 `utcnow()` 及 task runner 的时间写入改成显式 UTC 时区的 aware datetime。

### C04 数据模型不足以支撑完整业务

参考 HTML 第 1775—1821 行定义以下 18 表。`server/app/models.py` 已为 18 个表全部声明 SQLAlchemy 模型，表名与基线一致。当前实现并未完全兑现 ER 图提示的字段、关系和隔离能力。

`users`、`projects`、`videos`、`analyses`、`assets`、`video_assets`、`scripts`、`renders`、`authorizations`、`workflows`、`tasks`、`reviews`、`accounts`、`execution_nodes`、`task_logs`、`cost_records`、`publish_jobs`、`metrics`。

| 当前模型证据或缺项 | 影响 | 可执行修订 |
|---|---|---|
| 多数模型没有 `tenant_id`，只有 Project.name 做全局唯一约束。创建时间和更新时间字段覆盖不一致 | 难以确定数据隔离、更新冲突和审计范围 | 明确多租户是否属于 MVP。若需要，在核心业务表加入 `tenant_id`、必要的 `project_id`、一致的创建更新时间和 `version`。为自然键和重复任务定义唯一约束。 |
| ER 图提示 `tasks.node_id`，当前 `Task` 只有 workflow、name、task_type、adapter 等字段。`stage_code` 当前位于 `Workflow`，`Task` 没有 `stage_key` 或 `execution_node_id` | 逻辑阶段与执行设备无法精确关联，单个 Workflow 字段不能表示 19 个阶段任务 | 将阶段标识放到 Task 的 `stage_key` 或明确的工作流步骤实例中，执行设备引用独立为可空的 `execution_node_id`。设计任务、版本和租约约束。 |
| 参考 ER 图的 `reviews.render_id` 与当前 `Review` 只有 project_id、可空 video_id | 无法明确审核的是脚本、毛片还是某版成片，也未绑定通过时的版本 | 定义审核对象类型和对象版本，或分设脚本、毛片、成片引用字段。保存 reviewer、decision、reason、revision 和时间。 |
| 参考图按 video_id 描述 `renders`，当前 `Render` 只有 project_id、input_payload、output_uri、status | 原毛片、剪辑工程、最终成片、封面和版本关系难以区分 | 定义 `render_kind`、`version`、`parent_render_id`、`workflow_run_id`、对象校验和及状态，并建立所属视频或任务关系。 |
| 当前 `Authorization` 有 project_id、subject、scope、granted，未见到期、证据或撤销字段 | 无法执行授权过期、证据核验和撤销后的拦截 | 增加授权类型、适用平台或用途、证据引用、到期时间、状态、撤销时间和核验时间。N07 检查过期及已撤销授权。 |
| 当前 `PublishJob` 有 project、account、video_uri、scheduled_at、status，缺少渲染版本引用、确认人、幂等键和平台回执 | 重试可能重复发布，人工确认与平台成功混淆 | 保存成片版本、发布参数快照、确认人、幂等键、执行回执、平台内容 ID 和最终状态。 |
| 当前 `Account` 有 project_id、provider、external_account_id、secret_ref，未见账号唯一约束或用户/租户关系 | 账号归属、凭据引用和重复绑定规则不明 | 明确租户与授权主体、平台账号唯一键和凭据存放边界。账号秘密使用密钥服务或本地安全存储，普通业务表只保存引用。 |
| 当前 `Metric` 有 metric_name、metric_value、dimensions、recorded_at，没有 publish_job 引用或采集窗口语义 | 指标来源、时间区间和重复拉取不可追踪 | 增加发布任务关联、采集来源、观测时间、指标窗口、版本和去重键。明确平台授权失效时的回流状态。 |
| 当前 `CostRecord` 已有 provider、amount、currency 与 task_id，但没有 model、单位或估算/实际标记 | 多模型成本和账单口径无法比较 | 保存 model、数量单位、估算或实际标记、费率版本、关联 task 和记录时间。 |
| 当前 `TaskLog` 已有 level、message、context、created_at，未明确状态前后值、actor 和 correlation id | 不能据此审计完整状态转换或关联跨服务操作 | 增加事件类型、前后状态、attempt、correlation_id、actor 和结构化 payload 摘要。敏感内容和凭据不进入日志。 |

`ExecutionNode` 当前没有被 `Task` 外键引用。修订 ER 图时应同时标注每个外键字段、删除策略和唯一约束。`Script` 和 `Render` 当前以 project_id 关联，缺少图中视频级关系和内容版本链。若保留现有 18 表，应将这些关系落实到实际字段与约束。

18 表是核心业务表清单，不意味着所有协调数据都必须硬塞到现有字段。若暂不增加表，应把工作流阶段定义存入有版本的工作流定义，并为任务记录保存定义版本和阶段快照。否则改变 N01—N19 会使历史任务语义漂移。

### C05 状态图不能直接作为 API 状态契约

**证据** 参考 HTML 第 1564—1610 行列出草稿至完成的线性状态，以及 failed、retry、manual、cancel 异常链。当前 `TaskRunner` 实现单任务 `pending/running/succeeded/failed/cancelled`，client 的 `TaskStatus` 则使用 `queued/running/completed/failed`。API 与桌面模型状态命名尚未对齐，也没有表达审核拒绝回退、任务租约过期、发布排队和平台回执不确定。

**纠正** 将状态机拆成四类并写入 API 文档。

- `workflow_run` 表示整个生产运行，建议状态为 `draft`、`queued`、`running`、`waiting_review`、`waiting_local`、`completed`、`failed`、`cancelled`。
- `task` 表示单个阶段执行，建议状态为 `queued`、`leased`、`running`、`succeeded`、`retry_wait`、`failed`、`cancelled`。
- `review` 表示针对某一版本的审核，建议状态为 `pending`、`approved`、`changes_requested`、`rejected`。
- `publish_job` 表示发布计划和执行，建议状态为 `scheduled`、`awaiting_confirmation`、`leased`、`submitting`、`published`、`retry_wait`、`failed`、`cancelled`、`unknown_result`。

规定合法转换、触发主体、必需事件、重试次数和终态。审核退回必须指向被退回的版本及目标阶段。发布请求超时且结果未知时，应进入 `unknown_result` 并先核实平台回执，避免直接重复提交。取消任务与删除项目分开处理。

### C06 云地职责边界和数据协议缺失

**证据** 参考 HTML 第 1686—1732 行把任务调度、AI、生产、OSS、分析置于云侧，把 Agent、Mac 剪辑、Chrome 发布和人工确认置于本地侧。第 1509—1559 行时序图涉及下载、上传和回执，但未标明租约、权限、过期策略或断网行为。当前 `server/app/api/routes.py` 只有同步的任务创建、`/tasks/{id}/run` 和取消接口，`ExecutionNode` 仅有模型定义；没有远端 Agent 领取、续租、心跳、上传授权和回执接口。

**纠正** 固化以下边界。

- 云端保存项目、工作流、媒体元数据、权限、审核记录、排期和可审计执行回执。模型 API 与对象存储统一由云端服务端适配器管理。
- 本地 Agent 只领取被分配且未过期的任务，报告心跳、阶段进度和终态回执。Chrome 发布器只接收已经确认的发布参数和短期媒体访问授权。
- 大文件通过限定对象、动作和过期时间的签名 URL 传输。Agent 不接收云端长期凭据，云端不读取或持久化本地浏览器会话。
- 规定 Agent 断网、租约过期、时钟偏差、重复回执、人工中断和升级兼容行为。状态更新由云端校验租约 token 与任务版本后接受。
- 成片、草稿和封面回传后，云端以内容校验和、对象 ID、任务 ID、版本和上传回执登记。禁止仅依赖本地文件名判断是否为当前版本。

### C07 冲突隔离和幂等缺失

**证据** 当前 HTML 用单向箭头表达流程，没有描述多 Agent 领取同一任务、同一任务重试、用户并发修改脚本或重复发布的隔离方式。当前后端已具备 `TaskRunner` 的同步重试与取消逻辑，但 `Task` 没有租约、fencing token、输入版本或幂等键；任务执行接口也没有并发领取和重复回执语义。

**纠正** 在实现 Agent 和工作流前落实以下规则。

1. 每次运行分配唯一 `workflow_run_id`，每个阶段任务使用稳定的 `(workflow_run_id, stage_key, input_revision)` 幂等键。
2. 任务领取采用原子条件更新或数据库锁，写入 `lease_owner`、`lease_expires_at`、`lease_token` 和递增的 fencing token。租约有效时第二个执行器不得运行同一任务。
3. 用户编辑采用乐观并发控制。更新请求携带 `If-Match` 或 `expected_version`，旧版本写入返回版本冲突，并保留可见差异。
4. 每个产物及审核记录绑定输入版本和输出版本。回退重跑创建新版本，不覆盖已审核版本。
5. 发布操作先对发布任务和账号加唯一幂等约束，再执行外部动作。执行回执关联平台内容 ID，超时先核对再重试。
6. 使用 `correlation_id`、`workflow_run_id` 和 `task_id` 贯穿 API、Agent、日志、对象存储元数据及平台回执。

### C08 服务与文档契约尚未形成

**证据** 当前已有 SwiftUI 前端壳、FastAPI 路由、服务适配器、18 表模型、Alembic 初始迁移和最小 pytest。仍缺少媒体上传、工作流运行、审核提交、Agent 领取/续租/回执、发布确认和指标回流的完整请求响应契约；客户端任务 DTO 已按当前 TaskCreate schema 对齐，但尚未形成真实 HTTP 契约测试。

**纠正** 先冻结接口契约，再并行实现。至少为项目注册、媒体上传、工作流启动、任务状态、审核提交、Agent 领取与回执、发布确认、指标回流定义请求和响应 Schema。每个字段说明云地归属、是否可空、版本和错误码。OpenAPI 与前端类型应由同一契约生成或通过契约测试校验。API 文档需区分架构计划和已实现功能。

### C09 “开源项目”标签掩盖集成前置条件

**证据** 参考 HTML 第 957 行与第 1857—1904 行将九项作为 GitHub 项目能力展示。主 agent 提供的 GitHub API 核查结果显示，各项目许可证和维护状态不同，其中两项无 license、一项 Other/NOASSERTION、一项 AGPL-3.0，publisher 已归档。

**纠正** “开源项目”视图改成“候选项目与外部能力”。每项展示仓库可见状态、许可证闸门状态、维护状态、集成方式和验证日期。许可证通过是直接集成的必要条件之一，但不是接口、数据治理、运行时和稳定性已通过的证明。没有 license 或 NOASSERTION 项不得作为生产依赖。许可证未过闸门时，只能在清单中标为 pending，不进入默认构建、部署模板或 MVP 必选链路。

## 优先修订顺序与验收条件

| 优先级 | 修订项 | 验收条件 |
|---|---|---|
| P0 | 补齐生产迁移与配置校验 | 空库启动和迁移均成功。继续补充生产 profile 的 PostgreSQL/对象存储必填校验，避免静默选择 SQLite 与本地对象目录。 |
| P0 | 强制许可证闸门 | 九项均有固定版本、许可证文件证据、依赖许可证结论、集成方式、审批状态和审批人。`pending` 或 `blocked` 不进入生产依赖和发行物。 |
| P0 | 定义外部服务契约 | 每个托管模型和平台服务具有版本化 Schema、认证、错误码、超时、重试、限流、计费、数据留存、故障降级与契约测试。 |
| P1 | 统一项目、层和阶段注册清单 | 九项目、七层、N01—N19 的规范 ID 只有一份来源。所有视图和 API 文档使用同一标识。 |
| P1 | 定义 18 表字段、索引、外键和状态 | 审核、任务租约、执行设备、版本、账号、发布回执、指标时间窗均能在 Schema 中无歧义表达。迁移和 ER 文档一致。 |
| P1 | 明确云地 Agent 契约 | 有任务领取、续租、回执、过期、重复消息、版本冲突和断网恢复的契约测试。 |
| P1 | 拆分状态机 | 工作流、阶段任务、审核和发布分别具备合法转换表和终态定义。每个转换记录事件和 actor。 |
| P1 | 落实冲突隔离及幂等 | 并发领取同一任务只产生一个有效租约。重复回执不会重复生成产物或重复发布。过期 fencing token 被拒绝。 |
| P2 | 核验第三方项目可运行性 | 对九个项目逐项保存固定版本、许可审查结果、部署实测、资源需求、维护状态和替代方案。未验证项在 UI 和文档中显示为规划态。 |
| P2 | 校准前端和文档 | 前端标题、阶段名、层名和后端 OpenAPI Schema 一致。规划项与已上线能力可区分。 |

## 待产品或技术负责人定案

以下信息无法从参考图或当前工作区实现中确认，应作为明确的架构决策记录，而不宜由代码默认值代替。

- 生产数据库及对象存储的具体供应商、区域和数据保留期。
- 九个仓库的固定版本、许可证审查结论和可接受的集成方式。
- 数字人及 TTS 的服务供应商、数据处理区域、失败降级和成本预算。
- N05、N10、N13 的审核主体、超时处理和返工次数上限。
- 本地 Agent 的目标操作系统、同时在线节点数、任务租约时长和离线恢复窗口。
- 发布账号与平台授权的持有方式，以及各平台能否提供可靠的发布查询回执。
- 多租户是否属于 MVP 必需能力。若属于，应在首版迁移中落实租户隔离与访问控制。

## 参考位置

- 项目清单与职责：参考架构 HTML 第 875—957 行。
- 视图目录与层级摘要：第 959—974 行。
- 七层技术架构：第 1301—1390 行。
- 状态图：第 1564—1610 行。
- 云地协同：第 1686—1732 行。
- N01—N19：第 1735—1771 行。
- 18 表与关系：第 1775—1821 行。
- 九项目整合图：第 1857—1904 行。
- 后端配置：`server/app/config.py` 第 10—29 行。
- 数据库初始化：`server/app/db.py` 第 12—37 行。
- GitHub API 许可证与 archived 状态：主 agent 提供的核查结果，正式集成前需复核固定版本的仓库文件与传递依赖。
