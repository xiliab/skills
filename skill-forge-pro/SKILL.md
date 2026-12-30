---
name: skill-forge-pro
description: "创建、只读审计、整改与商业化规划高质量多文件 Agent Skill 包。当用户要求新建或从返工提炼 Skill、只读审校现有 Skill 缺陷、排查多技能触发重叠或规划免费版与付费版分界时使用；不用于执行目标 Skill 本身的日常业务，也不因普通编码、界面设计或文章润色触发。"
license: MIT
compatibility: "核心工具链仅依赖 Python 3.10+ 标准库，零第三方依赖；支持 macOS、Linux 与 Windows（已实测 Linux 与 macOS，Windows 代码兼容待实机验证）。独立基线对照与真实触发评测需要隔离上下文执行能力，不支持时降级为显式标注的自查。"
metadata:
  version: "2.2.1"
---

# skill-forge-pro

把 Skill 当作需要长期维护的工具包，先确认它能解决重复发生的真实问题，再让它容易开始、稳定执行、能够验证，并如实说明兼容与未验证边界。不要把一次性任务的提示词包装成 Skill，也不要为了凑门禁把每次小修改都套上全套重流程。

## 先选模式与轻重路径

动手前先确认模式与任务轻重；已有信息不再追问，仅在目标不清、涉及覆盖或权限变更、或关键产品取舍未定时集中询问一次：

| 模式 | 适用情境 | 核心路径 | 默认停止点 |
| --- | --- | --- | --- |
| **创建** | 从零新建，或从重复返工提炼新 Skill | 产品价值确认 -> 最小骨架与 3 条真实题 -> `without_skill` 基线 -> 实现与对照 -> 结构校验 | 交付可用 Skill 包 |
| **只读审计** | 用户只要求评审、审计或找隐患 | 读取全包 -> 需求适用表 -> `validate_skill.py` + 流程与兼容核查 -> P0/P1/P2 报告 | 交付报告后立即停止 |
| **整改** | 修复或精简现有 Skill | 需求适用表 -> 按需外部快照 -> 局部根因修改或脚本下沉 -> 回归验证 | 问题修复且无回归 |
| **商业化** | 规划收费分界、交付更新或体检已收费包 | 收费四问 -> 单源裁剪分界 -> 防抢单路由 -> 设备码 CLI 与只读节流更新 | 交付方案或只读体检结论 |

**轻重分级**：单处错链、补充说明或已知小修补直接修改并跑一次 `validate_skill.py`，不建快照、不跑辅助矩阵。当处于只读审计且未获用户后续整改授权时，严禁修改任何文件、创建快照或打包。

## 人机与隔离职责分工

下文的 `<python>` 指 Python 3.10+ 解释器（macOS 与 Linux 通常为 `python3`，Windows 通常为 `py -3`），`<forge>` 指本技能根目录：

- **Agent** 判断产品价值、触发边界、信息分层、语义原则与例外取舍。
- **程序（`scripts/`）** 执行确定、重复、失败敏感的结构校验、快照哈希、评估聚合与可复现打包。
- **隔离执行者** 在不继承作者上下文的干净会话中运行 `without_skill` / `old_skill` 基线与真实触发测试（当派发盲审时严禁传源码、辩护或旧分数）。
- **人** 裁决审美偏好、文案自然度与规则去留，不拿静态启发式或模型自评冒充真实效果证明。

## 主生命周期工作流

1. **创建**：先读 [产品设计与分层架构](references/product-and-architecture.md) 确认值得做；用 `scaffold_skill.py --dry-run` 预览最小目录（默认仅建实际用到的 `scripts,references,tests`，不为凑静态门禁预建空目录或非必要的 `evals/`）。再读 [评估规范与触发校准](references/evaluation-and-triggers.md)，用 `prepare_evaluation.py` 固定模型并先跑 `without_skill` 基线，再编写 `SKILL.md`（推荐 100-150 行）与确定性脚本；涉及批量写入或密钥时遵守 [高风险计划、兼容与凭据安全](references/plan-compatibility-security.md)。
2. **只读审计与整改**：先读 [审计、整改与反过拟合检查](references/review-remediation-overfit.md)，运行 `<python> <forge>/scripts/review_requirements.py <skill-path>` 建立需求适用表（重点核对凭据安全闭环、批量写入 `dry-run` 与个人数据隔离），再运行：
   `<python> <forge>/scripts/validate_skill.py <skill-path> --public --strict --weak-model --universal`
   校验器零报错只代表通过静态结构筛查，Skill 是否真有增益、流程是否合理须另行核查，并区分**已确认缺陷、合理取舍、未验证风险**。整改需要前后效果对照或无 Git 回退时，先用 `snapshot_skill.py` 在包外保存快照。
3. **版本、打包与商业化**：按 [发布、版本与商业化分界](references/publishing-versioning-monetization.md) 用 `version_skill.py` 预览并更新 `metadata.version`，发版运行 `package_skill.py`（需要附带评测集复验时加 `--include-evals`）。

## 按需辅助工具（非必跑门禁，仅在对应痛点出现时调用）

以下三项辅助脚本输出均为**启发式线索或人工决策参考**，不能当作自动放行或自动删改依据：

- **多技能词法重叠快筛（`trigger_matrix.py`）**：仅在管理多个易混淆 Skill 时调用，用于发现未声明排他职责边界（注意区分 `alongside/配合` 协同提及与 `不用于/交给` 排他转交）的候选对，并可用 `--focus <name> --emit-pairs` 导出兼容 `score_triggers.py` 的自然问句初稿；真实触发率仍须以宿主隔离实测为准。
- **反过拟合静态取证（`overfit_audit.py`）**：仅在从具体翻车案例提炼规则或核查盲审标尺时调用（传入 `--case-file <原案>` 核查源头指纹残留、无前提死禁令、盲审泄题与重复题充数），区分 `UNCHECKED` 与 `PASS`。
- **包外返工台账与成对消融整理（`rework_ledger.py`）**：仅在跨会话沉淀返工四元组或批量核对多条消融记录时调用（少于 10 条规则直接按 [审计、整改与反过拟合检查](references/review-remediation-overfit.md) 核对成对布尔与 Token 数据，无需初始化台账目录）。

## 资源导航

| 何时按需读取 | 参考文件 |
| --- | --- |
| 判断是否值得建 Skill、规划信息分层、弱模型可读性与阶段下一步提示 | [产品设计与分层架构](references/product-and-architecture.md) |
| 运行 `without_skill` 基线对照、真实触发多数票评测与多技能重叠快筛 | [评估规范与触发校准](references/evaluation-and-triggers.md) |
| 执行只读审计、填需求适用表、快照整改与反过拟合检查 | [审计、整改与反过拟合检查](references/review-remediation-overfit.md) |
| 设计批量写入计划校验与断点恢复、跨平台脚本、宿主中立及凭据闭环 | [高风险计划、兼容与凭据安全](references/plan-compatibility-security.md) |
| 撰写公开 README、SemVer 升版、确定性打包及单源 Free/Pro 商业化 | [发布、版本与商业化分界](references/publishing-versioning-monetization.md) |

## 完成与交付边界

交付时只报告文件路径、主要改动、脚本与测试真实退出码、已实测与未验证的宿主或平台范围、基线对照证据及剩余风险，不复述整份 `SKILL.md`；当维护正式规则文档时，禁止写入修订历史流水。
