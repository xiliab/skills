# 三大结构原型与质感 CSS 配方

返回 [主流程](../SKILL.md)。本文件保存 `ui-craft` 的完整结构原型细节与可复用 CSS 微配方；`greenfield` 模式可直接采用默认色温与字体，`brownfield` 模式只借用骨架与肌理，色值与字体须映射至宿主变量。

## 原型 A · 精密硬件仪表风

- **适用场景**：专业工具、音频影像、开发者产品、命令行可视化工具。
- **版式骨架**：紧凑模块化机舱网格（`1px` 内凹槽分割 + 物理旋钮/刻度盘/实时波形微构件），非对称主副屏。
- **字体搭档**：几何无衬线（`Plus Jakarta Sans` / `Geist`）+ 高占比等宽参数（`JetBrains Mono`，开启 `tabular-nums`）。跨平台缺字时以 `"PingFang SC", "Microsoft YaHei", sans-serif` 与 `ui-monospace, monospace` 兜底。
- **色温与肌理**：机加工深铝 `#0B0D10` -> 舱面 `#13161C` -> 浮层 `#1B1F27`；顶边 `1px` 高光倒角 `inset 0 1px 0 rgba(255,255,255,0.09)`；唯一信号色 `#E8A838`（琥珀）或 `#FF4F1F`（工业橙）。
- **标志性微构件**：SVG 精密刻度环、点阵状态灯、带快捷键标识（`⌘K`）的机械感主触发器。

## 原型 B · 独立杂志画报风

- **适用场景**：内容创作、器物电商、人文阅读、个人品牌与作品集。
- **版式骨架**：报刊非对称分栏（左窄索引栏 + 右宽满出血中画幅摄影 + 跨栏衬线大引语），依靠 `1px` 墨线与大留白而非圆角卡片分区。
- **字体搭档**：高对比衬线/宋刻（`Instrument Serif` / `Playfair Display` / `Noto Serif SC`）配克制无衬线正文；缺字时以 `Georgia, serif` 兜底。
- **色温与肌理**：`300g` 暖棉纸 `#F5F1E8` -> 画页 `#FAF8F3` -> 深炭墨 `#171614` -> 亚麻灰 `#6E675E` -> 赤陶印记 `#B84B29`，叠加 `2.5%` 纸张噪点肌理。
- **标志性微构件**：刊期编号眉头（`ISSUE N° 08`）、首字下沉或衬线斜体强调、票据齿孔分割线。

## 原型 C · 空间双层玻璃模组风

- **适用场景**：现代效率 App、旗舰产品发布页、模块化展示台。
- **版式骨架**：非对称 Bento 互锁网格（`7:5` 主次比例），嵌套容器严格遵守同心圆角公式 `R_outer = R_inner + Padding`。
- **字体搭档**：现代人文无衬线（`Satoshi` / `General Sans` / `PingFang SC`）+ 等宽指标列（开启 `tabular-nums`）。
- **色温与肌理**：雾洞石浅调（`#ECEAE4 -> #F7F6F2 -> #FFFFFF`，强调色 `#141618`）或深林矿石暗调（`#0E1714 -> #15221E -> #1D2E29`，强调色 `#42CE9F`）。
- **标志性微构件**：双层内发光边框（Double-Bezel Card）、内联 SVG 微趋势线（Sparkline）与分段滑块胶囊。

## 可注入的 CSS 质感微配方

使用 CSS 变量并提供安全回退值，确保脱离特定主题文件仍可正常渲染：

```css
/* 1. 同心双倒角器物卡片（消除塑料单粗框） */
.atelier-card {
  border-radius: 24px;
  padding: 12px;
  background: var(--host-surface, var(--surface-1, #FFFFFF));
  box-shadow:
    inset 0 1px 0 rgba(255, 255, 255, 0.10),
    0 1px 2px rgba(0, 0, 0, 0.08),
    0 18px 38px -12px rgba(0, 0, 0, 0.22);
  border: 1px solid var(--host-hairline, var(--hairline, rgba(24, 24, 27, 0.10)));
}

.atelier-card__inner {
  border-radius: 12px; /* 24px - 12px = 12px 严格同心 */
}

/* 2. 极轻微物理胶片/纸张肌理层（打破数码塑料死平感） */
.atelier-grain::after {
  content: "";
  position: absolute;
  inset: 0;
  pointer-events: none;
  opacity: 0.032;
  background-image: radial-gradient(currentColor 0.65px, transparent 0.65px);
  background-size: 12px 12px;
}

/* 3. 等宽对齐数字指标 */
.metric-num {
  font-family: var(--font-mono, "JetBrains Mono", ui-monospace, monospace);
  font-variant-numeric: tabular-nums;
}
```
