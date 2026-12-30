# 评估规范与触发校准

返回 [主流程](../SKILL.md)。本文件规定 `without_skill` / `old_skill` 基线对照、隔离执行证据、主观人类盲选，以及真实触发率评测规范。

## 目录导航

- [按任务属性拆分客观门槛与主观偏好](#按任务属性拆分客观门槛与主观偏好)
- [准备评估工作区与固定比较基线](#准备评估工作区与固定比较基线)
- [隔离上下文运行与四类必留证据](#隔离上下文运行与四类必留证据)
- [聚合报告与匿名人类盲选](#聚合报告与匿名人类盲选)
- [触发评估：候选快筛与真实宿主多数票](#触发评估候选快筛与真实宿主多数票)
- [失败九因归类与停止标准](#失败九因归类与停止标准)

## 按任务属性拆分客观门槛与主观偏好

评估前先界定任务类型：**客观型**由文件结构、数值集合、退出码或脚本断言验证；**主观型**核心取决于视觉美感、口吻自然度或创意体验；**混合型**兼具刚性约束与人类口味。客观合规率、主观人类偏好、耗时与 Token 用量必须分开报告，不得捏合成单一总分，也不得用模型打分替代真实用户的主观选择。

测试题库保存在目标包的 `evals/evals.json`，每题包含 `id`、`name`、`prompt`、`expected_output`、`files` 与可验证的 `expectations` 数组。新建模式在大量编写规则前先准备至少 **3 道互不重复的真实任务**（覆盖常规主路径、易漏分支、相邻不越界或只读停止点）。

## 准备评估工作区与固定比较基线

- **新建模式（`create`）**：基线为不加载任何技能的 `without_skill`，必须在编写完整规则前先跑完基线，看清裸模型已经能做对什么。
- **整改模式（`improve`）**：基线为编辑前通过 `snapshot_skill.py` 冻结在包外工作区的 `old_skill`（`skill-snapshot/`），未留编辑前快照时不得拿正在修改的目录冒充旧版。

固定单一模型与隔离执行者生成评估计划（测多模型须分设不同 `iteration-N`，禁止跨模型混算均值）：

```bash
python3 <forge>/scripts/prepare_evaluation.py <skill-path> --mode create --iteration 1 --model <model-id> --executor <isolated-runner>
python3 <forge>/scripts/prepare_evaluation.py <skill-path> --mode improve --iteration 1 --model <model-id> --executor <isolated-runner>
```

目标目录位于 `skills/` 扫描根下时，默认工作区自动落到同级的 `skill-workspaces/<skill-name>-workspace/`，防止快照被宿主误扫为重复技能。

## 隔离上下文运行与四类必留证据

按 `run_plan.json` 在干净隔离会话中分别运行基线与 `with_skill`（相同请求、初始文件、工具权限与模型，真实加载目标 Skill 目录而非将正文复制进提示词）。每个 `run-N/` 落盘四类证据：
1. `outputs/`：实际产出的交付文件；
2. `execution.json`：记录实际 `model`、`executor` 及加载包的 64 位 SHA-256 `skill_hash`（由 `snapshot_skill.py <skill-path> --dry-run --json` 获取，`without_skill` 为 `null`）；
3. `timing.json`：记录 `total_tokens`、`duration_ms` 与 `total_duration_seconds`；
4. `grading.json`：逐条记录 `expectations` 的 `passed` 与真实文件或脚本输出 `evidence`，程序能查的不靠 Agent 目测。

## 聚合报告与匿名人类盲选

所有运行完成后执行聚合与离线匿名对比页生成：

```bash
python3 <forge>/scripts/aggregate_evaluation.py <workspace>/iteration-1
python3 <forge>/scripts/generate_review.py <workspace>/iteration-1
```

程序产出 `benchmark.json`、`benchmark.md` 与本地 `review.html`（隐去版本身份并排展示，支持导出 `feedback.json`）。向用户展示证据与对比页后停下等待反馈，收到反馈前不再连续改写 Skill。

## 触发评估：候选快筛与真实宿主多数票

触发优化必须严格区分**静态词法提示**与**真实宿主路由测量**：

1. **按需候选快筛（`trigger_matrix.py`，仅作线索）**：当本机同时装有多个相邻技能时，可先运行 `trigger_matrix.py <skills-root> --focus <skill-name> --emit-pairs <workspace>/draft-triggers.json` 找出未声明排他转交（注意 `Works alongside X` 或 `配合 X` 属于协同提及，不算排他划界）的候选重叠对，并导出不含任何技能名暗示的自然问句草稿。**词法相似度不能证明真实模型会触发或漏触发。**
2. **固定题集与 60/40 分层留出集实测（`score_triggers.py`）**：准备 8-10 条应触发真实请求与 8-10 条易混淆不应触发请求，经用户确认后冻结题集。必须在真实宿主路由环境（或官方触发评测运行器）中不带暗示地实际观察是否选中目标 Skill，严格模式每题至少运行 **3 次且为奇数次**。
   - 改写 `description` 阶段只允许看 60% 训练集（`--phase train` 自动隐藏 40% 保留集）：
     ```bash
     python3 <forge>/scripts/score_triggers.py <eval-set.json> <candidate-results.json> --skill-path <skill-path> --phase train --strict --output <workspace>/trigger-train.json
     ```
   - 最终选版用 `--phase select --baseline-report` 核对 40% 保留集：仅当**保留集准确率上升，且正向召回率与反向排除率均未下降**时才标记 `recommended: true`。缺乏隔离条件时必须注明「保留集未独立」。

## 失败九因归类与停止标准

效果不理想时先比较基线与带 Skill 的真实运行轨迹定位根因（触发失准、首次引导缺失、默认值不当、应脚本化而未脚本化、缺写后读回或幂等恢复、平台宿主假设错误、README 误导、测试盲区、或非 Skill 导致的原始输入不足），只针对确由 Skill 设计造成的问题做最小修改。

当用户确认满足使用、客观门槛达标无回归，或继续修改的边际收益低于额外 Token 与维护开销时立即停手，若复杂规则相对原版或裸模型无明显净收益，优先做减法。
