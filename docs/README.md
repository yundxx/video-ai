# 云剪 AI 文档索引

所有项目文档、架构图与 HTML 原型集中在本目录。源码和测试仍在各自工程目录。

## 本轮 DDD / UI 设计

- [工程执行规范：DDD 拆解、UI 定稿与可追溯交付](20261221-工程执行规范-ddd与ui.md)
- [需求分析：九候选项目 DDD 重组与 HTML UI 定稿](10-需求分析.md)
- [九个候选项目真实后端模块审计](20261221-九项目后端模块审计.md)
- [DDD 领域拆分与重组/调用顺序](20261221-ddd领域拆分与调用设计.md)
- [HTML UI 定稿原型（全屏 Three.js 单次开屏：深空尘埃→五旋臂星系→量子 AI 核心，播完自动进入工作台）](20261221-ui云剪工作台-prototype.html)
- [交互式 DDD 领域重组动效图（领域/阶段/仓库/迁移，SVG 中继光流 + 拖拽缩放）](20261221-architecture-ddd重组图.html)
- [开发日志](00-开发日志.md)
- [独立纠正审查](20261221-纠正审查.md)
- [HTML 粒子开屏升级验收（当前：星系→量子 AI 核心，参考 threejs-particle-demo）](20261221-html粒子开屏升级验收.md)
- [HTML 动效升级验收（历史：全息帧开屏 + DDD 动效图）](20261221-html动效升级验收.md)
- [HTML 独立验收（历史：旧卡片/静态图 revision）](20261221-html验收报告.md)
- [验收与修订记录](20261221-验收与修订记录.md)
- [前后端开发计划（需求澄清版）](20261221-前后端开发计划.md)
- [预算控制设计：单视频 ¥10 硬上限](20261221-预算控制设计-单视频10元硬上限.md)
- [M0 工程底座：需求计划与验收清单](20261221-M0工程底座-需求计划与验收清单.md)
- [M0 验收报告（真实命令、结果、限制与纠正）](20261221-M0验收报告.md)
- [M0 原始回归日志](evidence/m0-verify.log)
- [M0 真实 XCTest 套件输出（7 tests, 0 failures）](evidence/m0-xctest.log)
- [M0 环境证据](evidence/m0-environment.txt)
- [M1 工作区/素材/授权：需求计划与验收清单](20261221-M1工作区素材授权-需求计划与验收清单.md)
- [M1 工作区/素材/授权验收报告（真实命令、结果、限制与纠正）](20261221-M1验收报告.md)
- [M1 最终全量门禁日志（M1_VERIFY_OK）](evidence/m1-verify.log)
- [M1 真实 XCTest 套件输出（10 tests, 0 failures）](evidence/m1-xctest.log)
- M1 原生 GUI 截帧：`evidence/m1-native-*.webp`（14 张，见验收报告对照表）
- [M1.1 素材版本/VideoSource/流式体验：需求计划与验收清单](20261221-M1.1素材版本来源分页-需求计划与验收清单.md)
- [M1.1 验收报告（不可变版本、版本级授权、来源管理、Range、真实进度/取消、分页）](20261221-M1.1验收报告.md)
- [M1.1 最终全量门禁日志（M11_VERIFY_OK）](evidence/m11-verify.log)
- [M1.1 真实 XCTest 套件输出（11 tests, 0 failures）](evidence/m11-xctest.log)
- [M1.1 原生 GUI 实测观察摘录](evidence/m11-native-observations.md)；截帧 `evidence/m11-native-*.webp`（10 张，见验收报告对照表）
- [M2 需求计划与验收清单（IN PROGRESS）](20261221-M2工作流渲染编排与本地AI-需求计划与验收清单.md)
- [M2 阶段记录：后端工作流/FFmpeg/Dry-run/原生页面/真实阻塞](20261221-M2阶段记录-后端工作流与DryRun.md)
- [M2 阻塞交付说明（非最终验收）](20261221-M2阻塞交付说明.md)
- [M2 收尾报告：BLOCKED 检查点，不是验收通过](20261221-M2收尾报告.md)
- [M2 免费本机平替收尾说明（N03/N04/N19；不需要梯子或用户操作）](20261221-M2免费平替收尾说明.md)
- [M2 开源平替准入政策与候选清单（最终口径：自制/Apple平替已撤下）](20261221-M2开源平替准入政策与候选清单.md)
- [M2 后端部分门禁日志（PARTIAL，不是最终验收）](evidence/m2-backend-partial-verify.log)
- [M2 XCTest（12 tests, 0 failures）](evidence/m2-xctest.log)
- M2 原生截帧：`evidence/m2-native-*.webp`（工作流、运行详情、任务中心、发布列表/详情、草稿编排画布）
- [M2 原生 NSSavePanel 导出副本（真实落盘，SHA 与不可变最终成片一致）](evidence/m2-native-export-accepted.mp4)

## 现有首轮工程说明

- [后端契约](backend.md)
- [开源集成与依赖冲突矩阵（首轮）](open-source-matrix.md)
- [macOS 前端（首轮）](frontend.md)
- [首轮纠正报告](correction-report.md)
- [首轮验收报告](acceptance-report.md)
- [参考架构原件](reference/architecture-reference.html)

## 文档状态约定

- “源码事实”：仓库固定 commit/实际路径审计所得；附来源 URL。若未能复核 SHA/API/许可，明示不确定。
- “目标设计”：本系统将来的 DDD/领域图，不代表已实现/部署。
- `pending`：license、归档状态、接口或运行状态还需要审核；不能在 UI 中显示为生产已接入。
