# SkillOpt-Lite — arXiv:2607.03451

> SkillOpt-Lite: Better and Faster Agent Self-evolution via One Line of Vibe。Yifei Shen (LMMs-Lab)、Bo Li (LMMs-Lab/NTU MMLab)、Xinjie Zhang (Microsoft)；v1 2026-07-03，cs.SE。技术报告体（"In this report"）。

## 一句话
把 skill 优化形式化为零阶（Zeroth-Order）优化并用 PAC 学习理论审计现有流水线，据此砍到最小可行管线：轨迹落盘成文件 + coding agent 自主探索 + 独立验证 gate，结果比全套 SkillOpt 更快更强，还顺手推广成 HarnessOpt。

## 它的 editor/循环机制
- 形式化：f(s)=E[R(H(M,z,s))]，梯度不可得 → ZO oracle。Table 1 把文献逐一映射到 ZO 算子：
  - Reflexion/Voyager = 1 点估计；SkillOpt/Trace2Skill 的 mini-batch = 多点估计；SkillCat 对比分析 = 中心差分；SkillAdapter = 坐标下降；edit budget = trust region；rejected buffer = control variate。
  - 关键分歧：经典 ZO 是盲扰动，而 agent rollout 是可读的语义轨迹 → skill 优化其实是"语言介导的程序编译/调试"。
- 三原则：
  - (1) 跨轨迹 consensus mining（PAC：压低稳定性系数 βexp 防单例过拟合）；
  - (2) 独立验证 gate（PAC：验证集把 βexp 从泛化界里除掉；点名 SkillCat/SkillAdapter/Trace2Skill 的 gate 用训练失败样本克隆、违反独立性）；
  - (3) Bitter Lesson：模型够强时给它原始文件系统工具直接看日志，胜过精心设计的拓扑。
- 循环（editor=**optimizer model**，即接入的 coding agent/Copilot）：
  - 每条轨迹独立落盘 → 用 bash/file 工具在 token 预算内探索、聚类失败 → 按最小修改原则出 compact patch（候选 skill S̃）。
  - **gate：独立 validation 集上必须超过当前分才接受，超历史最优才覆写 best_skill.md，被拒的进日志**。
  - 砍掉了 SkillOpt 的 mini-batch 合并、LR 调度、slow update、rejected buffer。
- HarnessOpt 扩展：解除文件路径限制即可改 harness 代码。
  - Round-0 由诊断 subagent 出结构化 proposal、**人工批准**；之后自动循环。
  - 护栏 = allowlist 限定可改文件 + 沙箱 smoke test(N=5) + 全量 validation + git reset 回滚 + feature toggle + 统计死区 Δ 滤噪。

## 关键数字
- 六 benchmark：SearchQA、Spreadsheet(Bench)、ALFWorld、LiveMath、OfficeQA(离线版)、DocVQA；五模型：GPT-4o、GPT-5.4-nano/mini、GPT-5.4、GPT-5.5。LiveMath/OfficeQA 划分从 2:1:7 调成 2:2:6（原 val 只有 10–20 题、方差太大）。
- LiveMath：GPT-5.5 73.6 vs SkillOpt 64.8（**+8.8**）；GPT-5.4-nano 55.7 vs 30.3（**+25.4**），nano 55.7 **超过 GPT-5.4+SkillOpt 的 54.0**。Spreadsheet GPT-5.4：79.4 vs 61.5。收敛：10 batch 内更陡、天花板更高。
- 动机实验（Fig 2）：Copilot 单 batch、**无验证**直接改 skill，LiveMath/DocVQA 竟超 SkillOpt 4 个 epoch；但 Spreadsheet **掉到初始以下**——论文自己承认这证明闭环验证必不可少。
- HarnessOpt（SpreadsheetBench）：GPT5.4-nano 0.7758 > GPT5.5+SkillOpt 0.7620；skill+harness 联合最优（GPT5.5 0.8577）。
- 落地形态：VS Code Copilot 扩展，一条 slash 命令触发整个循环（/skillopt-loop rounds=10 batchsize=40 target=...）——标题里的 "one line of vibe"。

## 与本项目的关系
- editor 盘点表一行；提案把我们的循环"寄生"在 SkillOpt 系上，这篇是该系的最小化+理论化版本，宿主候选之一。
- 它的 gate 正是提案要批判的对象："validation 总分升才接受"——总分会掩盖个体 regression（10 修好 5 弄坏总分仍升）。它把 gate 的**统计独立性**讲清楚了，但完全没碰**逐题 regression 与事前预测**；其"统计死区 Δ"只在 HarnessOpt 里粗糙出现，恰是提案 B 方向（e-process gate）的前身。
- Fig 2 的 Spreadsheet 负结果是"无验证的 edit 会破坏"的现成实证，可直接引作动机；ZO/PAC 框架是我们讨论"gate 的统计性质"时的理论对话对象。

## 提案陈述核对
| 提案陈述 | 核对结果 |
|---|---|
| 把 skill 优化形式化为零阶（zeroth-order）优化 | 属实（abstract + §2.1，含完整 ZO 算子映射表） |
| proposer 出候选改动 | 机制属实、**术语是转述**：论文里 skill 循环的角色叫 "optimizer model"，产出候选 skill S̃ 过独立 validation gate；"proposal/proposer" 字眼只出现在 HarnessOpt 的 Round-0（诊断 subagent 出 proposals、人工批准）。盘点表若写 "zeroth-order proposer" 建议改为 "optimizer model（ZO 视角）" |
