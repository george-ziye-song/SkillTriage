# Continual Harness — arXiv:2605.09998

> Continual Harness: Online Adaptation for Self-Improving Foundation Agents。Seth Karten* (Princeton)、Joel Zhang* (ARISE Foundation) 共同一作，另有 Princeton 数人、Chi Jin、Kiran Vodrahalli (Google DeepMind)；v1 2026-05-11（正文标注 Date: May 12, 2026）。

## 一句话
把 Gemini Plays Pokémon（GPP，首个通关多部宝可梦 RPG 的 AI）里"人读轨迹、人改 harness"的手工循环自动化：agent 在**单一连续 episode 内不重置**地边玩边让 Refiner 改自己的 prompt/子agent/技能/记忆，并进一步扩展成模型权重与 harness 的 co-learning。

## 它的 editor/循环机制
- 前史：GPP 人在环打通 Blue（2025-05）、Yellow Legacy 硬核模式（2025-08）、Crystal（2025-11）；后期给模型 meta-tools（define_agent、run_code、notepad）后它自发造 pathfinder、命名战术等——"涌现的 continual-harness 行为"。
- harness 四组件 H=(p, G, K, M)：system prompt / sub-agents / skills（文本启发式+可执行程序）/ memory。
- Refiner（与 agent 同一个模型）：warmup W 步后每 F 步读最近轨迹窗口 τ(t−F:t)，找失败签名（导航死循环、tool 调用失败、目标停滞、错过探索）。
  - 跑**四趟 pass 对 prompt/sub-agents/skills/memories 施 CRUD 编辑**（原文："runs four passes over the harness applying CRUD edits to system prompt, sub-agents, skills, and memories"）。
  - 形式上 p 是整体替换 Δp，G/K/M 是 create/read/update/delete；编辑经与 agent 相同的 meta-tool API 落地。
- gate 是什么：**没有**。Ht+1 = Ht ⊕ Δ 直接进下一步上下文；无 validation、无 accept/reject、无回滚（全文 grep "gate/rollback/revert" 只命中游戏内战斗决策 gate）。
  - 失败签名单调累积，是它对抗退化的唯一机制。
- 与 GEPA 等对照：prompt 优化法需要整 episode 重置；这里 mid-episode 更新、reset-free。
- co-learning 外环：Gemma-4 在活的 harness 里跑 K=256 步 DAgger rollout → pairwise PRM 打分 → 低分窗口由 Gemini-3.1-pro 教师重标 → soft SFT（LoRA，3 epoch，5e-6）；模拟器存档跨迭代续玩。

## 关键数字
- 评测：Pokémon Red（18 里程碑）/ Emerald（31 里程碑），指标=累计按键数到里程碑；Gemini 3 Pro/Flash/Flash-Lite，≥3 seeds 取中位。
- 三条件：Hmin（帧+ASCII 地图+按键）/ Hexpert（PokeAgent 人工 harness：A* 寻路、属性表、伤害计算器）/ HCH（三变体：from scratch、bootstrap frozen、bootstrap updating）。
- **成本降四成**：Emerald + Pro，from-scratch HCH 100% 里程碑 @ 中位 $130，Hmin 98% @ $215，≈40% 成本降且不掉完成度，严格 Pareto 占优；bootstrap 变体 96–100% @ $110–140。
- 能力下限：Flash 高方差（bootstrap-updating 80%@$42 vs Hmin 77%@$30）；**Flash-Lite 上所有 CH 变体（3–13%）反而差于 Hmin（20%）**——弱模型用不好 harness，进化反而有害。
- 技能自证：导航技能相对 Dijkstra oracle 的路径成本差从近 50% 收敛到个位数（in-loop 修复）；Hmin 全程 0 次技能调用。
- co-learning：Gemma-4 在 Red 上逐迭代推进里程碑（+2~+5），未训练 baseline 零推进；无 warmup 的 Qwen3.5 出不了新手村（阴性对照）。

## 与本项目的关系
- editor 盘点表一行（Refiner：轨迹窗口 → prompt/子agent/技能/记忆的 CRUD），与提案表述完全吻合。
- 全表里**最裸奔的一家**：无 gate、无预测、无回滚，regression 完全不设防——是"我们的 predictor 可以插进任何有 editor 的系统"主张里空白最大的插槽。
- reset-free 场景使"全量重跑验证"从贵变成**根本不可行**（环境状态不可复位），这把提案"事前预测代替事后重跑"的价值推到极端，可用作 motivation 的强例。
- Figure 3/4（组件被反复改写、少数组件吃掉多数更新）是"edit 集中且反复"的实证，可支持我们 dependency index 只需覆盖少数热点组件的假设。

## 提案陈述核对
| 提案陈述 | 核对结果 |
|---|---|
| Princeton+Google DeepMind | 基本属实；补充：共同一作 Joel Zhang 的单位是 ARISE Foundation，严格写法是 Princeton + ARISE Foundation + Google DeepMind |
| agent 边打宝可梦边改自己的 harness，全程不重置 | 属实（reset-free、mid-episode 更新是核心卖点；自动化实验在 Red/Emerald 上跑，GPP 前史覆盖 Blue/Yellow Legacy/Crystal） |
| Refiner 对 prompt/子agent/技能/记忆做 CRUD | 属实（§1/§3.1 原文即此四对象 + CRUD；细节：p 是整体替换，G/K/M 才是严格 CRUD） |
| 成本降四成 | 属实但**范围要限定**：仅 Emerald + Gemini 3 Pro 的 from-scratch 对 Hmin（$130 vs $215 ≈ −40%）；Flash 高方差、Flash-Lite 反而全面变差。引用时勿写成普适结论 |
| （隐含）它有某种 gate | **无**：Refiner 编辑直接生效，无验证无回滚——盘点表可注明"gate=无" |
