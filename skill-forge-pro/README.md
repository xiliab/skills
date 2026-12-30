# skill-forge-pro

## 有什么用

`skill-forge-pro` 是一套面向 AI 编程与创作助手的多文件 Skill 创建、只读审计、整改、评测与打包工具包。它完整保留上游 `oil-skill-creator`（MIT）的产品定义、基线对照、60/40 留出集触发评分、快照整改与确定性打包生命周期，并提供三项**按需调用**的本地辅助诊断脚本：多技能 `description` 词法重叠候选快筛、反过拟合与盲审泄题静态取证、以及包外个人返工与成对消融证据整理。

使用本工具包可产出结构职责清晰的 `SKILL.md + references/ + scripts/ + tests/ + evals/` 技能包、按 `P0 / P1 / P2` 分级的只读审计报告、隔离会话效果对比页 `review.html`，以及字节级可复现的 `.skill` 归档包。

## 安装

本包采用宿主中立的标准 `skills/<skill-name>/` 目录结构，请按你实际使用的运行环境安装到对应宿主技能目录后重启或刷新会话（仅将文件写入普通外部目录不会自动向本机命令行宿主完成注册）：

1. **直接交给你的 AI 助手（Agent）安装本地目录**：
   ```text
   请读取本机 skill-forge-pro 目录中的 SKILL.md 与全部配套文件，并将其安装到当前宿主环境的 skills 目录中。
   ```
2. **手动部署到宿主技能目录**：
   - 将 `skill-forge-pro/` 整个文件夹复制或软链接至目标宿主读取的个人全局 `skills/` 目录或当前工作区 `skills/` 目录下。
   - 若使用 `.skill` 归档包（标准 ZIP 格式），直接解压至目标 `skills/` 根目录即可；需连同内置 `evals/evals.json` 一并分发复验时，打包请加 `--include-evals`。

## 配置

**无需额外配置，也无需任何外部 API Key。**

- 技能包目录本身全程保持只读。
- 仅当你主动调用 `rework_ledger.py` 记录个人返工笔记时，数据默认写入当前系统用户主目录下的 `.skill-forge-pro/`（可通过 `--data-dir <路径>` 或环境变量 `SKILL_FORGE_HOME` 指定），不会修改任何技能包源码。

## 使用

安装到目标宿主后，直接用自然语言描述任务：

- **从头创建或从返工提炼 Skill**：「我每次发版前都要手工核对配置、版本号和导出目录，请先判断值不值得做成 Skill，划清脚本与 Agent 分工并给出最小多文件包。」
- **只读审计（不改文件）**：「只读审计这个现有 Skill 目录，建立需求适用表并检查弱模型可读性、凭据边界和过拟合风险，按 P0/P1/P2 给报告后停下。」
- **按需排查多技能重叠**：「扫描我本机 `skills/` 目录下的所有技能，筛出未声明排他边界的候选重叠对，并为目标技能导出触发评测初稿。」
- **快照整改与效果对照**：「先给这个规则臃肿的老 Skill 留外部快照，把可算检查下沉为脚本，并用未参与提炼的新任务对比整改前后效果。」

## 兼容性与运行环境

- **运行时依赖**：仅需 **Python 3.10+** 标准库，零第三方依赖（macOS 与 Linux 通常使用 `python3`，Windows 通常使用 `py -3`）。
- **平台验证状态**：已在 Linux 与 macOS 环境完成单元测试与命令行实测；Windows 采用 `pathlib` 与 `os.replace` 实现（静态检查通过，待实机验证）。
- **宿主能力边界**：完整 `without_skill` / `old_skill` 基线对照、真实触发率测量与盲审需要宿主支持启动干净上下文的隔离执行者；静态校验脚本只证明格式与规则表面合规，不能代替真实模型触发与任务实测。

## 数据、权限与适用边界

- **离线零外传**：包内全部脚本仅在本地读写你显式指定的目录或外部 `skill-workspaces/`，不发起联网请求，也不收集或上传任何凭据。
- **辅助工具不作自动放行门禁**：`trigger_matrix.py`（词法候选提醒）、`overfit_audit.py`（静态指纹与题面去重提示）和 `rework_ledger.py`（成对消融参考）均只提供人工复核线索，不会自动删改规则，也不把静态全绿冒充泛化或路由证明。
- **适用边界**：本技能只负责 Skill 的设计、审计、整改、评测与打包；**不用于**执行目标 Skill 本身的业务任务，也**不接管**日常业务编码、UI 界面制作或普通文章润色。

## 测试与复验

在 `skill-forge-pro` 根目录运行：

```bash
# 1. 运行全量脚本与边界反例单元测试
python3 -B -m unittest discover -s tests -v

# 2. 运行公开严格静态结构校验
python3 -B scripts/validate_skill.py . --public --strict --weak-model --universal

# 3. 生成包含 evals/evals.json 的可复验归档包
python3 -B scripts/package_skill.py . --include-evals --public --strict --weak-model --universal
```
