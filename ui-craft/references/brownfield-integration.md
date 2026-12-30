# 存量设计系统接入协议（Brownfield Integration）

返回 [主流程](../SKILL.md)。当目标页面接入既有产品仓库、品牌规范或宿主 CSS 变量体系（如 `--host-*`、`--brand-*`、`--theme-*`）时，必须遵守本协议，严禁强行把宿主品牌色或字体覆盖为 `ui-craft` 的预设色板。

## 必须保留的宿主资产

1. **品牌主色与语义色**：保留宿主定义的 `--host-accent`、背景底色、文字墨色与 hairline 变量，不在局部页面硬编码冲突的新品牌色。
2. **既有字体变量栈**：优先复用宿主 `--font-display`、`--font-body`、`--font-mono`。仅当宿主完全缺失等宽字体变量时，以增量方式补齐 `--font-mono: ui-monospace, monospace` 与 `font-variant-numeric: tabular-nums`。
3. **既有间距与栅格基准**：若宿主已建立 4px/8px 间距阶梯，圆角与内边距优先取用该阶梯上的整数值。

## 允许执行的增量精修

- 修正主标题与正文字阶比至 `>= 2.4x`（优先只调整字号比例与行高，不更换宿主字族）。
- 修复嵌套容器同心圆角，使 `R_outer = R_inner + Padding`（允许误差 `±2px`）。
- 为金额、版本号、计数与统计数字补齐 `font-variant-numeric: tabular-nums`。
- 将界面中的 Emoji 图标替换为 `1.5px` 统一线宽几何 SVG（使用 `stroke="currentColor"` 继承宿主颜色）。
- 移除未经标注来源的夸张数字口号，或补齐可核验的 `data-source` 来源说明。

## 典型变量映射示例

```css
.atelier-card {
  background: var(--host-surface);
  border: 1px solid var(--host-hairline);
  border-radius: 20px;
  padding: 8px;
}

.atelier-card__inner {
  border-radius: 12px; /* 20px - 8px = 12px */
}

.primary-cta {
  background: var(--host-accent); /* 保留宿主品牌蓝等既有主色 */
}
```
