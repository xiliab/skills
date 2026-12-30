---
name: flow-tolerance
description: 多层弹窗链粉碎折叠与极端弱网断连死保草稿规范。当用户要求优化审批/客服/表单交互流、消除套娃确认弹窗、减少点击步数，或为输入框与异步提交加固 504 超时防丢稿容错护甲时启用。
metadata:
  author: 黎龙晓 (LLXiao · xiliab.online)
  package: xiliab/flow-tolerance
  version: 3.0.0
  license: MIT
  provenance: 提炼自销售智能体与智能客服上线前驻场清零 260 项交互卡点与 38 个故障死胡同的一线实战
---

# 多层弹窗链折叠与极端弱网锁稿护甲 (xiliab/flow-tolerance v3.0)

本规范来自一线工位驻场走查 **260 项交互病灶** 的实战铁律：低劣业务系统的两大死穴，一是**“套娃弹窗折返链”**（点一条数据要跳页、填弹窗、再弹“确定提交吗？”二次确认、确定后还把列表踢回第一行）；二是**“报错即毁稿”**（用户敲了半屏字遇上一次 `504` 超时，表单刷新瞬间归零）。

## 一、粉碎套娃弹窗链：同屏 Master-Detail 单键流（6 步 -> 1 步）

1. **左列队列 + 右栏原位工作台**：
   - 将 `列表页 -> 详情子页 -> 编辑弹窗 -> 二次确认框 -> 跳回列表丢滚动条` 彻底折叠进同一视口：左 `1/3` 为实时待办队列（支持 `J / K` 或上下键秒切），右 `2/3` 为带附件与多语气模板的原位审阅编辑舱。
   - 点击放行后，当前单标记完成并**自动平滑聚焦下一单**，全程 `0` 路由跳转、`0` 遮罩打断、`0` 滚动位置丢失。
2. **用“乐观即时生效 + 5s 非阻塞撤回（`⌘Z`）”取代模态确认框**：
   - 所有可逆业务动作（放行、归档、改状态、采纳 AI 草稿）一律点击即刻生效，并在底栏浮出非阻塞胶囊 `✓ 已放行单据 · 撤回 ⌘Z (5s)`。
   - 仅不可逆的物理销毁或大额对外扣款才保留单层确认框，且必须直接列出影响行数与金额。

## 二、拔网线级“零丢稿护甲”（Zero-Data-Loss Draft Armor）

凡涉及用户输入超过 10 个字或挂载附件的组件，必须内置本地持久化与幂等续发机制：

```ts
// 标准防丢稿状态机契约（先落本地快照，2xx 成功才清理，报错绝不清空 UI 状态）
const draftKey = `xiliab:draft:${routeId}:${entityId}`;

// 1. 每次按键 250ms 防抖写入本地持久化存储（IndexedDB / namespaced localStorage）
onInputChange((nextText, attachments) => {
  saveSnapshot(draftKey, { text: nextText, attachments, updatedAt: Date.now() });
});

// 2. 提交遇 504 / Offline / 429 时：严禁 resetForm() 或卸载组件！
try {
  await postWithIdempotencyKey(endpoint, payload, currentAttemptIdempotencyKey);
  clearSnapshot(draftKey); // 仅服务端明确 2xx 后才清快照
} catch (err) {
  // 保持输入框一字不改，切换底栏为琥珀色原位续发态：[⚡ 网络超时草稿已锁死 · 一键带原稿重试]
  setInlineFaultState({ lockedBytes: byteLength(payload.text), canRetryImmediately: true });
}
```

## 交付前“拔网线 + 连点”双压测门禁

- [ ] **弹窗清零检查**：常规审核/回复流无任何阻塞式“您确定吗？”模态黑罩弹窗，单条处理点击数 `<= 1–2 次`。
- [ ] **504 拔网线实测**：在输入框敲入长段文字后模拟 `504` 接口失败或断网刷新，草稿与已挂附件 **100% 原位完好保留**，且可一键带原稿续发。
- [ ] **幂等防重发**：弱网下连续狂点提交按钮不会产生重复工单或重复消息。
