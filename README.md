# xiliab/skills

黎龙晓（LLXiao · [xiliab.online](https://xiliab.online/) · [GitHub](https://github.com/xiliab)）开源的实战级 Agent Skills 仓库，兼容 **Claude Code**、**Cursor**、**Codex** 及支持标准 `SKILL.md` 规范的 AI 编程与创作宿主。

## 重磅推荐 Flagship

| Skill | 版本 | 结构 | 核心能力 |
| --- | --- | --- | --- |
| [`skill-forge-pro`](./skill-forge-pro) | `v2.2.1` | 26 文件（零依赖 Python 3.10+ 标准库） | 多文件 Agent Skill 创建、只读审计、外部快照整改、规范化去重 60/40 留出集触发评分、词法碰撞快筛与反过拟合静态取证（保留上游 `oil-skill-creator` MIT 生命周期并扩展按需诊断工具） |

## 视觉 · 交互 · 产品工程旗舰系列

| Skill | 版本 | 领域 | 核心能力 |
| --- | --- | --- | --- |
| [`ui-craft`](./ui-craft) | `v3.1.0` | 视觉 · 7 文件 | 器物级界面骨架、字阶与材质精修规范；显式区分新建独立页（`greenfield`）与存量设计系统接入（`brownfield`），附确定性 HTML/CSS 只读审计脚本 `scripts/audit_ui_craft.py` |
| [`aesthetic-slides`](./aesthetic-slides) | `v3.0.0` | 视觉 | `1920×1080` 舞台等比锁死与黑曜发布会 / 活页模切彩签 / 包豪斯红黑网格 / 东方宋刻竖排四大异质演示母版 |
| [`visual-styles`](./visual-styles) | `v3.0.0` | 视觉 | 瑞士 Riso 套色齿孔副券、暗房黄铜拱门刻度、东方天青月洞竖排界格三媒介装帧海报规范 |
| [`motion-micro`](./motion-micro) | `v3.0.0` | 交互 | 两段式共享源点防挤压生长、三档真实阻尼弹簧矩阵、高斯磁吸耦合与三层 `translateZ` 景深视差 |
| [`flow-tolerance`](./flow-tolerance) | `v3.0.0` | 交互 | 粉碎三层套娃确认弹窗为同屏秒审台、`250ms` 按键级本地快照字节锁、`504` 断网零丢稿与 `5s` 非阻塞 `⌘Z` 撤回 |
| [`product-hierarchy`](./product-hierarchy) | `v3.0.0` | 产品 | 高密度工作台三轮降噪、焦点金库舱、零竖线精算台账与 `blur(3.5px)` 眯眼双锚点验收 |
| [`product-architecture`](./product-architecture) | `v3.0.0` | 产品 | AI 产品去单行聊天框套壳、目标—步骤—成品空间对象拓扑、原表证据溯源链与模块级局部锁稿活画布 |

## 日常沟通与决策实用系列

- [`human-writer`](./human-writer)（去套话改写）· [`tactful-reply`](./tactful-reply)（得体回话）· [`messy-distiller`](./messy-distiller)（群聊脱水）· [`decision-buddy`](./decision-buddy)（清醒决策）· [`slow-travel`](./slow-travel)（松弛慢行）

## 快速安装

### 方式一：使用 `npx skills` CLI 安装指定子包（推荐）

```bash
npx skills add xiliab/skills --skill skill-forge-pro
npx skills add xiliab/skills --skill ui-craft
```

### 方式二：克隆仓库并安装到对应宿主目录（零 Node 依赖）

```bash
git clone --depth 1 git@github.com:xiliab/skills.git /tmp/xiliab-skills

# Claude Code (~/.claude/skills/)
mkdir -p ~/.claude/skills && cp -R /tmp/xiliab-skills/skill-forge-pro ~/.claude/skills/

# Cursor (.cursor/skills/)
mkdir -p .cursor/skills && cp -R /tmp/xiliab-skills/ui-craft .cursor/skills/

# Codex (~/.codex/skills/)
mkdir -p ~/.codex/skills && cp -R /tmp/xiliab-skills/skill-forge-pro ~/.codex/skills/
```

## 开源许可

全仓采用 [MIT License](./LICENSE)。其中 `skill-forge-pro` 完整保留上游 `oil-oil` (`oil-skill-creator`) MIT 版权声明。
