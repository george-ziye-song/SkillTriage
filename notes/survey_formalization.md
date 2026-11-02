# Self-Evolving Agents Survey 的形式化框架 — arXiv:2507.21046

> A Survey of Self-Evolving Agents: What, When, How, and Where to Evolve on the Path to Artificial Super Intelligence。已发表于 TMLR (01/2026)。本笔记只覆盖第 2 节的形式化(topics_guide 说只需要这部分),供写论文时统一 notation 用。PDF/txt 在 downloads/papers/2507.21046_SelfEvolvingAgentsSurvey.*。

## 符号系统(原文 §2)

- **任务** T = (E, g):环境 E + 目标 g。环境是 POMDP:(S, A, T, R, Ω, O, γ),feedback r = R(s, a, g) 可以是分数或文字。
- **Agent 系统** Π = (Γ, {ψᵢ}, {Cᵢ}, {Wᵢ}):
  - Γ = 架构/控制流(节点序列,图或代码结构;多 agent 协作结构也在这)
  - ψᵢ = 节点 i 的 LLM(权重)
  - Cᵢ = 节点 i 的 context(prompt Pᵢ + memory Mᵢ)——**skill 文档就住在这里**
  - Wᵢ = 节点 i 的工具/API 集合
  - 节点策略 π_θᵢ(·|o),θᵢ = (ψᵢ, Cᵢ)
- **Self-evolving strategy**:f(Π, τ, r) = Π′。吃(当前系统、轨迹、feedback),吐出新系统。
- **目标**:max_f Σⱼ U(Πⱼ, Tⱼ) —— 优化对象是 **f**,不是某个 Π;而且**沿途每个任务的 utility 都计入**。
- **operational definition** 三条:更新必须依赖经验(轨迹/自产数据/环境反馈)、必须产生持久的 policy 改变(不是一次性指令跟随)、系统要有自主探索机制。

## 两条最有用的推论(claude_assessment 也点过)

1. 优化的是 f 而不是 Π ⇒ 论文评的应该是"进化策略"本身的性质。
2. 沿途每个任务都计入 ⇒ **实验必须报告 evolution curve(演化曲线),不能只报终点分数**。SEAGym 就是按这个思路做的评测。这直接支持我们 T3 的"单调性违例"列。

## 和 SkillTriage 的对应

| 我们的对象 | survey 记号 |
|---|---|
| skill 文档 | Cᵢ 的一部分(context) |
| skill edit | 一次只改 {Cᵢ} 的 f 应用:f(Π, τ, r) = Π′,其中仅 C′ ≠ C |
| editor / optimizer | f 的实现载体 |
| 我们的核心问题 | 在应用 f 之前,per-task 的 U(Π′, T) − U(Π, T) 中的负项(breakage)可否被预测 |
| audited gate | 改造 f 的接受规则:用预测的风险集合决定验证哪些 T、是否接受 Π′ |
| T3 的单调性指标 | Σⱼ U 视角下,拒绝坏 edit ⇒ 曲线更单调 |

写论文时可以直接沿用这套 notation(引 2507.21046),避免自造符号。
