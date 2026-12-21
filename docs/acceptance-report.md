# 云剪 AI 首轮交付独立验收报告

## 结论

首轮工程部分通过。任务请求体契约测试、三项核心项目所属层回归断言、S3 未实现时显式失败测试均已落盘。后端最终 pytest 为 3 passed，Alembic 初始迁移成功，Lead 在最终代码 revision 上报告 `swift build` 通过。客户端已建立 14 个产品导航项，并清晰展示云端优先和本地 Mac 可选辅助边界。

前后端任务请求体、三项项目映射和成功状态名的既有问题均已修复。剩余问题包括 ORM 关系未覆盖 ER 图提示、Mac Agent 尚未形成端到端协议，以及客户端工作流仍显示演示阶段。Swift build 已在当前 revision 通过；Swift test 仍受宿主缺少 XCTest SDK 阻塞。整体仍为**部分通过**。

## 验收范围与证据

对照参考图[docs/reference/architecture-reference.html](docs/reference/architecture-reference.html)，检查根说明、前后端文档、SwiftPM 客户端、FastAPI 路由、SQLAlchemy 模型、Alembic 迁移和测试。主要证据如下。

| 检查项 | 结果 | 证据与说明 |
| --- | --- | --- |
| 参考图 14 个系统视图 | 通过，客户端对应关系部分通过 | 参考图列有 14 个架构视图，见[architecture-reference.html:959–974](docs/reference/architecture-reference.html#L959-L974)。客户端枚举也有 14 个导航项，见[AppModels.swift:19–31](client/Sources/YunjianCore/AppModels.swift#L19-L31)。客户端导航是产品页面，和参考图的 14 张架构视图不是同一组内容。 |
| 9 个核心开源项目 | 数量与职责映射通过 | 后端注册 9 项，测试核对关键职责及三项层级映射，见[architecture.py:16–26](server/app/architecture.py#L16-L26)和[test_app.py:24–44](server/tests/test_app.py#L24-L44)。候选项目许可证和源码运行状态仍须按[开源矩阵](docs/open-source-matrix.md)逐项过闸门。 |
| 7 层架构 | 数量通过，规范显示名仍待统一 | 后端 `LAYERS` 为 7 项，见[architecture.py:6–14](server/app/architecture.py#L6-L14)。测试已断言三项关键项目层级；参考图与代码对于“访问层”“数据基础设施层”的显示名仍需统一或加稳定 layer ID。 |
| N01—N19 工作流阶段 | 后端元数据通过，客户端仍是演示展示 | 后端按 N01—N19 生成 19 阶段，见[architecture.py:28–43](server/app/architecture.py#L28-L43)，测试断言阶段数为 19。客户端工作流页目前使用 4 个演示步骤，见[YunjianApp.swift:564–589](client/Sources/YunjianApp/YunjianApp.swift#L564-L589)，文档也注明样例尚未连接真实状态，见[frontend.md:13–15](docs/frontend.md#L13-L15)。 |
| 18 张核心表 | 名称数量通过，ER 关系失败 | 后端元数据列有 18 个表名，见[architecture.py:45–49](server/app/architecture.py#L45-L49)，模型均有定义，见[models.py:17–207](server/app/models.py#L17-L207)。与参考 ER 图相比，`scripts` 和 `renders` 只关联项目而没有视频外键，`tasks` 没有阶段键或执行节点外键，`reviews` 没有 render 外键，`publish_jobs` 没有 render 外键。参考关系见[architecture-reference.html:1777–1819](docs/reference/architecture-reference.html#L1777-L1819)。 |
| 云地协同 | 设计边界通过，端到端能力未完成 | 参考图区分云端生产中心和本地 Mac 执行端，见[architecture-reference.html:1686–1732](docs/reference/architecture-reference.html#L1686-L1732)。客户端明确显示本地 Agent 未连接，见[YunjianApp.swift:738–765](client/Sources/YunjianApp/YunjianApp.swift#L738-L765)。后端当前提供项目、工作流和任务路由，但没有 Agent 领取、心跳、租约续期或回执接口，见[routes.py:98–232](server/app/api/routes.py#L98-L232)。 |
| 后端基本闭环 | 通过 | pytest 覆盖健康检查、架构数量、项目更新、工作流更新、任务运行、存储适配器明确失败与删除，见[test_app.py:19–95](server/tests/test_app.py#L19-L95)。最终执行结果为 3 passed。 |
| 存储适配器冲突隔离 | 通过，S3 尚未实现且明确失败 | 注册器只报告已实现的 local 存储；选择 S3 会抛出明确异常，并有回归测试防止静默写入本地磁盘，见[registry.py](server/app/adapters/registry.py)与[test_app.py](server/tests/test_app.py)。 |
| Swift 构建与测试 | build 通过，测试受宿主 SDK 阻塞 | Lead 在最终代码 revision 实测 `swift build` 通过。`swift test` 因宿主缺少完整 XCTest SDK 报 `no such module: XCTest`；验收 agent 另一次启动被 sandbox-exec 拦截。 |
| 架构纠正文档时效 | 通过 | [correction-report.md:4–5](docs/correction-report.md#L4-L5) 已改用仓库内 `reference/architecture-reference.html`，并记录 `server/tests/test_app.py` 已存在；C08 证据段已区分已实现首轮 API 与仍待形成的完整 Agent/媒体契约。 |

## 前后端契约复核

revision 4 已修正 `TaskPayload`。客户端创建工作流任务时仍由 `APIClient.createWorkflowTask` 直接发送该模型，见[APIClient.swift:65–67](client/Sources/YunjianCore/APIClient.swift#L65-L67)。模型现在编码为 `name`、`task_type`、`input_payload`、`adapter` 和 `timeout_seconds`，见[AppModels.swift:215–243](client/Sources/YunjianCore/AppModels.swift#L215-L243)，与后端 `TaskCreate` 字段相符，见[schemas.py:63–69](server/app/schemas.py#L63-L69)。新增的[testTaskPayloadMatchesBackendCreateSchema](client/Tests/YunjianCoreTests/AppModelTests.swift#L21-L35)检查了关键字段并断言不再发送 `prompt`。源码与编码测试通过静态核对，Swift XCTest 本轮受宿主 SDK 阻塞，未能执行。

客户端 `TaskStatus` 已改为 `succeeded` 表示后端成功，界面文案仍显示“已完成”，见[AppModels.swift:93–106](client/Sources/YunjianCore/AppModels.swift#L93-L106)；后端执行成功状态为 `succeeded`，见[task_runner.py:46–55](server/app/services/task_runner.py#L46-L55)。真实 DTO 接入仍需要端到端请求/响应契约测试。

## 检查命令与结果

后端检查由验收 agent 在独立 SQLite 临时库上运行。

```text
PYTHONPATH=. YC_DATABASE_URL=sqlite:////tmp/cloudcut-final2.sqlite3 .venv/bin/pytest -q tests
3 passed in 1.00s

YC_DATABASE_URL=sqlite:////tmp/cloudcut-final2-migrate.sqlite3 .venv/bin/alembic upgrade head
Running upgrade -> 0001_initial, create the eighteen CloudCut tables
```

Swift 检查记录如下。

- Lead 在当前 revision 独立运行 `swift build`，结果为 `Build complete! (3.87s)`。
- Lead 运行 `swift test` 时，宿主缺少 XCTest SDK，命令报 `no such module 'XCTest'`；新增契约测试已落盘，待具备完整 XCTest SDK 的环境执行。
- 验收 agent 另一次 Swift 重跑尝试被 `sandbox-exec: sandbox_apply: Operation not permitted` 拦截，未把该环境问题归因于业务源码。
- Lead 另行报告 Uvicorn `/health` 返回 `status=ok`，架构 API 返回 9 项目、7 层、19 阶段、18 表。该项属于 Lead 提供的运行证据，本轮未另开服务进程复测。

## 修复建议

1. **P1** 补齐阶段任务、执行节点、视频版本、审核对象、发布成片和指标来源关系，或在文档中明确哪些 ER 关系留待后续；为关系删除策略补充测试。
2. **P1** 定义 Agent 任务领取、租约、心跳、回执和断网恢复 API。未实现前继续把 Mac 节点标为未连接，并避免静态“云端就绪”状态被理解为真实健康检查。
3. **P1** 将客户端工作流演示阶段替换为 `GET /api/v1/architecture` 与工作流/任务 API 的真实数据，并补端到端请求/响应契约测试。
4. **P1** 在具备完整 Xcode/XCTest SDK 的环境中执行新增 Swift 契约测试。
5. **P2** 统一七层规范标签或为显示标签增加稳定 layer ID。

报告仅写入 `docs/acceptance-report.md`。前后端源文件与其他文档未改动。
