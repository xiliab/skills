# ui-craft

面向 App 页面、桌面软件与品牌落地页的器物级界面精修 Skill 包，在「新建独立页（`greenfield`）」与「接入存量设计系统（`brownfield`）」之间显式分流，并附带零第三方依赖的静态 HTML/CSS 只读审计脚本。

- **原作者**：黎龙晓 (LLXiao · xiliab.online)
- **许可协议**：MIT（见 [LICENSE](LICENSE)）
- **当前版本**：`3.1.0`

## 核心价值与痛点

普通界面提示词常陷入「只换背景色不改骨架」或在存量项目中强行覆盖宿主品牌色与字体。`ui-craft` 将版式原型、存量 Token 保留协议与可计算的视觉规则拆开治理，并用确定性脚本拦住高频 AI 模板味缺陷。

## 最终交付产物

- 经模式分流的页面/组件结构与样式代码（保留宿主设计系统变量或套用三大结构原型之一）；
- `scripts/audit_ui_craft.py` 的结构化只读检查报告（文本摘要或 `--json`）及明确退出码（`0` 通过、`1` 违规、`2` 输入错误）。

## 安装方式

1. **交给 Agent 安装**（推荐）：将本技能目录 `ui-craft/` 放入宿主的 Skills 扫描目录（或从托管仓库读取完整路径后由 Agent 安装）。
2. **命令行安装**（托管至 Git 仓库后可用）：`npx skills add xiliab/skills --skill ui-craft`（注：Node.js 仅用于 `npx` 安装器，Skill 自身运行不依赖 Node.js）。

## 配置与密钥要求

**无需额外配置**。不依赖任何 API Key、环境变量或外部服务。

## 使用方式与自然语言触发示例

- `greenfield` 新建：「帮我设计一个独立咖啡器物品牌落地页，去掉 AI 模板味，做出独立杂志画报感。」
- `brownfield` 存量：「这个存量业务页已经用了 `--host-*` 品牌蓝变量，在不改品牌色前提下帮我精修字阶、圆角和数字对齐。」
- 静态核验：「用 ui-craft 的脚本检查 `sample.html` 在 `brownfield` 模式下是否合规。」

## 运行时依赖、已实测平台与宿主降级

- **运行时依赖**：仅 Python 3.10+ 标准库，零第三方包。
- **已实测平台**：Linux 与 macOS；Windows 代码兼容，待实机验证。
- **能力降级**：本包仅执行静态 HTML/CSS 解析校验，无法替代无头浏览器截图渲染与人类审美验收；未做浏览器实机渲染时应显式标注为待验收。

## 数据流向与隐私边界

`scripts/audit_ui_craft.py` 为纯本地只读工具，仅读取用户显式传入的 `.html/.htm/.css` 文件并输出到标准输出，不联网、不修改源文件、不保存用户数据。

## 不适用场景与相邻 Skill 分工

- **高密度 SaaS 后台、财务台账、数据看板、CRM 与 KPI 降噪**：交给 `product-hierarchy`。
- **共享源点几何形变、物理弹簧参数、磁吸 Dock 与 3D 景深视差动效**：交给 `motion-micro`。

## 单测与自检命令

```bash
python3 -m unittest discover -s tests -v
python3 scripts/audit_ui_craft.py <html_or_css_path> --mode greenfield
python3 scripts/audit_ui_craft.py <html_or_css_path> --mode brownfield --json
```
