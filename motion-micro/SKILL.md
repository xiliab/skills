---
name: motion-micro
description: 源点连续几何形变、物理弹簧示波调校与多层 3D 景深视差动效规范。当用户要求为网页或应用注入高级交互动画、灵动岛式卡片展开、阻尼弹簧手感、磁吸 Dock 或多层全息视差卡片时启用；不用于静态界面版式骨架与材质精修（交给 ui-craft），也不用于高密度后台台账降噪（交给 product-hierarchy）。
metadata:
  author: 黎龙晓 (LLXiao · xiliab.online)
  package: xiliab/motion-micro
  version: 3.0.0
  license: MIT
  provenance: 提炼自织影 (Zhiying) 24fps 镜头运动曲线与机械阻尼手感工程实践
---

# 空间连续形变与物理弹簧动效工程规范 (xiliab/motion-micro v3.0)

顶级交互动效的质感来自**物理因果与空间连续性**，而不是在死板页面上乱加闪烁或旋转。本规范提供可直接写入 React / Framer Motion / 纯 CSS 的精确弹簧物理公式、源点生长编舞与多层 `translateZ` 景深视差架构。

## 一、共享源点空间生长（Shared-Origin Spatial Morph）

1. **废除 0ms 屏幕中央黑罩弹窗**：任何从胶囊、卡片或按钮点开的详情层，必须从触发源自身的包围盒 `(x, y, width, height, borderRadius)` 连续生长至目标尺寸，收起时原路缩回触发源。
2. **两段式内容防挤压时序**：
   - 外壳几何与圆角过渡：`380ms–460ms`（Framer Motion `layout` / FLIP）；
   - 内部新增明细行：延迟 `70ms`（待容器撑开至 `35%+` 后）再以 `translate3d(0, 10px, 0) -> 0` + `opacity: 0 -> 1` 错峰浮现，彻底杜绝展开中途文字被窄容器挤成竖条的丑态。

## 二、三档真实物理弹簧参数矩阵（彻底封杀位移 linear）

除持续旋转的指示器外，严禁对任何空间位移或缩放使用 `linear` 或 `ease-in`：

| 交互体量 | 典型组件 | Spring 物理参数 `(stiffness / damping / mass)` | 纯 CSS 高精度近似曲线 |
| :--- | :--- | :--- | :--- |
| **微触瞬态** | 按钮按压、开关、胶囊点选 | `440 / 34 / 0.75`（零过冲清脆回弹） | `170ms cubic-bezier(0.22, 1, 0.36, 1)` |
| **空间折展** | 灵动岛展开、侧栏抽屉、分栏切换 | `300 / 27 / 1.00`（临界阻尼快起柔落） | `380ms cubic-bezier(0.19, 1, 0.22, 1)` |
| **磁吸惯性** | 拖拽释放归位、磁吸 Dock 邻近放大 | `235 / 19 / 1.05`（`<3.8%` 真实惯性微过冲） | `540ms cubic-bezier(0.34, 1.42, 0.42, 1)` |

### 邻近高斯磁吸耦合公式（macOS Dock / 工具栏）
鼠标悬停第 $x_0$ 枚元素（或连续光标坐标 $x_c$）时，第 $i$ 枚元素的缩放由高斯距离衰减连续驱动，而非生硬单点放大：
$$s_i = 1 + 0.42 \cdot \exp\!\left(-\frac{(x_i - x_c)^2}{2\sigma^2}\right)$$

## 三、三层 Z 轴分离 3D 光学视差卡（Multi-Plane Depth Parallax）

不要只把整张平面图做生硬 2D 旋转——真正有立体感的卡片必须拆出 **3 层真实 Z 轴景深** 并配动态反光与反向投影：

```css
.parallax-stage { perspective: 860px; }
.parallax-card {
  transform-style: preserve-3d;
  /* rx, ry 严格限制在 ±11deg 内，克制才显高级 */
  transform: rotateX(var(--rx)) rotateY(var(--ry));
  box-shadow:
    calc(var(--ry) * -1.4px) calc(var(--rx) * 1.6px + 24px) 48px rgba(0, 0, 0, 0.48);
}
.parallax-layer-bg    { transform: translateZ(0px) scale(1.05); }
.parallax-layer-foil  { mix-blend-mode: screen; /* 径向高光随光标反向滑移 */ }
.parallax-layer-badge { transform: translateZ(28px); } /* 前景徽章与主标真实悬浮脱离卡面 */
```

## 四、120fps 合成红线与 0.25x 慢镜验收门禁

- [ ] **纯 GPU 合成属性**：动画帧仅更新 `transform` 与 `opacity`，零 `top/left/width/height` 布局抖动。
- [ ] **连点打断稳态**：在动画进行到一半时快速连点反转 5 次，运动速度连续衔接，无跳变闪烁、无状态卡死。
- [ ] **0.25x 慢放逐帧清白**：慢放四倍观察，无圆角闪回直角、无文字溢出裁切；必带 `prefers-reduced-motion: reduce` 无障碍降级。
