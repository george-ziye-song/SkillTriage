# 段式闸门(seg-gate)实现 spec —— 实现前给用户过目

> 2026-09-25;**2026-09-26 按 `phase14_directives.md` §一 加入 4 条修订(1.1 段起点另测、1.2 slow update 留痕+剥离、1.3 作用域、1.4 按 seed 配对),规则本体不动。**依据 `phase13_directives.md` §5.2 与 `phase13_decision.md` §四的 7 条硬约束。**预注册:本文定稿后不再改规则;实现 = 在 `runs/x13/repo_bseg`(从 `runs/x3/repo_b35` 复制,已含沙箱与 reflect 留痕补丁)的 `skillopt/engine/trainer.py` 加一个由 `evaluation.seg_gate_m`(默认 0 = 关,行为与上游逐字节一致)控制的分支。**

## 〇、上游现状(实现要贴着它)

- 每步:rollout(train minibatch=2)→ reflect → rewrite → 候选 skill → **selection eval = valid_seen 40 题 × k=1**(`sel_env_num` 对 SSB 实际 = 40,`results.jsonl` 40 行)→ `evaluate_gate`:`cand_score > current_score` 才接受(再 `> best_score` 记 new best),否则拒;拒的 edit 进 rejection buffer 供后续步的 optimizer 看。`current_skill` 永远是最近一次接受的候选。
- 每步实测 44–57 分钟(35B 臂 12 步 ≈ 9.8 h)。

## 一、规则(m = 3,12 步 = 4 段,最后一段整段,不存在不足 3 步)

```
段 s 起点 = S0(段 1 为 init;其后为上一段的判决结果)
  第 1、2 步(seg_pos=1,2,"盲收"):
      照常生成候选 C1(基于 S0)、C2(基于 C1)
      照常跑 40 题 × k=1 的 selection eval,记 selection_hard —— 只记录,不判决
      current_skill := 候选(blind_accept)
  第 3 步(seg_pos=3,"段末"):
      照常生成候选 C3(基于 C2);照常跑 40×1 记 selection_hard
      段末比较:C3 与 S0 各跑 40 题 × k=3(同场、交错:S0 k1→C3 k1→S0 k2→…)
          每题通过率 = hits/3;d = mean_over_40(rate_C3 − rate_S0)
          d > 0  → seg_keep:current_skill := C3,S0' := C3
          d ≤ 0  → seg_rollback:current_skill := S0,C1/C2/C3 全部丢弃,它们的 edit 进 rejection buffer(与逐步臂"拒了就进 buffer"同义)
终点 = 第 12 步段末判决后的 current_skill
```

对应约束:①盲收步照样记 40×1 分(观测用);②预算写死 = 段末每侧 40×3,盲收步的 40×1 不计入决策预算、报告单列;③配对口径 d>0,平局(d=0)= 回滚;④m=3 固定;⑤共享 seed / 起点 / executor / infra / pandas / 同日 init;⑥判读照 §5.2;⑦只在 35B 上做。

## 二、逐步 gate 的**决策级**对照(约束 1 的用途;Phase 14 修订 1.3)

每一步(含盲收)除 `selection_hard` 外再记两个布尔,不参与任何决策:
- `stepwise_would_accept_vs_prev`:`cand_hard > 上一状态的 selection_hard`(上一状态 = 本候选实际基于的 skill;段起点的分用它自己的 40×1 分,段 1 用 baseline eval)。**这就是逐步 gate 在同一条链上会做的判决**。
- `stepwise_would_accept_vs_segstart`:`cand_hard > 段起点的 selection_hard`。

报告里给"每一步上逐步 gate 会不会收 / 段末 k=3 实际保留了哪些"的**决策级**对照表。**这不是链级反事实**:真实逐步链里若 C1 被拒,C2 会基于 S0 而不是 C1 生成,后续全部分叉;**链终点的比较仍依赖跨链(按 seed 配对,见 §五)**。

## 三、落盘

- `steps/step_NNNN/`:上游全部文件不变(`candidate_skill.md`、`selection_eval/`、`step_record.json`、`trajectory_digest.json`、`ranked_edits.json`…)。
- 段末步多一个 `segment_eval/{start_k1,start_k2,start_k3,cand_k1,cand_k2,cand_k3}/results.jsonl`(各 40 行)与 `segment_eval/decision.json`(`d`、逐题 rate 对、`decision`)。
- `step_record.json` 新增:`seg_id`(1–4)、`seg_pos`(1–3)、`action ∈ {blind_accept, seg_keep, seg_rollback}`、`stepwise_would_accept_vs_prev`、`stepwise_would_accept_vs_segstart`、`seg_start_k3`、`seg_cand_k3`、`seg_d`(段末步)、`budget_decision_rollouts`(累计,段末 +240)、`budget_obs_rollouts`(累计,每步 +40)。
- `skills/skill_vNNNN.md` 照上游每步存(盲收步存候选;回滚步存 S0),链终点 = `skill_v0012.md`。
- 段起点的 k=3 分(**判决用,缓存**):段 1 的 S0 = init,在链开始时跑一次 40×3;之后 seg_keep 时 C3 的 k=3 结果直接作为下一段起点分(不重跑,同一份轨迹),seg_rollback 时沿用本段起点分。这样每段的决策预算恰好 = 候选侧 40×3 = 120,与逐步臂 3 步 × 40 × 1 对齐;起点侧只在链开始多花 120。
- **Phase 14 修订 1.1(观测用,新鲜)**:每段开始时对段起点**再跑一次 40×3**,落盘 `segment_eval/start_fresh_k{1,2,3}/`;**判决仍用缓存分**(保持与逐步臂"1 次新测量 vs 1 次缓存测量"的结构对齐),但记录 `seg_start_k3_fresh`、`seg_d_fresh = mean(rate_C3 − rate_S0_fresh)`、`decision_if_fresh`。理由:缓存分刚赢过一次比较,有向上的选择偏差 → 系统性偏向回滚;两种判决都能离线算出来。成本每段 +120,一条链 +360(约十几分钟)。

## 四、与上游其它机制的关系(要用户确认的两处)

1. **slow update**(`optimizer.slow_update_samples=8`,逐步臂开着):上游在 epoch 末触发,把内容追加进 skill。**Phase 14 裁决:不改上游**(与 A1/B1 可比),但把不对称量化:
   - **逐次留痕**:每次触发写一行 `slow_update_log.jsonl`:`epoch`、触发时的 `step`、当时的 `action`(blind_accept / seg_keep / accept…)、`slow_action`、追加块的字节数与 md5;两类臂都记(逐步臂由事后脚本从 `slow_update/epoch_*/slow_result.json` 汇总成同格式)。
   - **事后剥离消融(零链)**:链终点 skill 剥掉全部 `<!-- SLOW_UPDATE_START/END -->` 块再评一次 held-out;若剥掉后段式 vs 逐步的差不变,slow update 不是解释,否则报两个数。
2. **rejection buffer**:回滚时 C1/C2/C3 的 edit 进 buffer,标 `rejected_by=segment`;逐步臂标 `rejected_by=gate`。optimizer 看到的 buffer 格式不变。

## 五、held-out 审计(只审终点 + 同日 init)

每条段式链:终点 `skill_v0012.md` 280 × k=8(T=0.7,multi 30)+ 同日 init 280 × k=8;与逐步臂同日交错采集。
**Phase 14 修订 1.4:按 seed 配对,不是 3 seed 均值**:`Δ_s = heldout(seg_s) − heldout(step_s)`,s ∈ {43(B1'), 44(B2), 45(B3)};主统计量 = 3 个 Δ_s 的符号一致性 + 逐题 sign-flip 配对置换(题内配对,三 seed 合并)。**n=3 只给方向不给显著性**;判读照 §5.2,但"段式 > 逐步"要求 **3/3 同向**,2/3 记为"不定";段式更差 → 盲收引入的坏改动超过批量验证收益,是"候选池质量决定结局"的支持。**tie 频率单独报**(k=3 × 40 题下应罕见,>1 次要讨论)。

## 六、限定(写进结果)

- 前 m−1 步盲收,依赖候选池质量;只在 35B 上做,**不做"段式普遍更好"的声称**;9B 上大概率更差。
- 段末 k=3 的刻度是 1/120 = 0.83 分,比逐步的 2.5 分细;这是方法的一部分(验证侧批量化),不是额外优势。
- 段起点分复用同一份轨迹(§三末),起点侧没有重新采样;若担心"起点分偏乐观/悲观"可在报告里加一次事后重评。

## 七、实现自测(开跑前必过)

1. `seg_gate_m=0` 时 trainer 与上游逐字节同行为(跑 1 步,step_record 字段集合与上游一致)。
2. `seg_gate_m=3` 干跑 3 步(train.num_epochs=... 或 steps 截断):盲收两步 action 正确、段末生成 6 个 results.jsonl 各 40 行、`decision.json` 的 d 与手算一致、回滚后 `skills/skill_v0003.md` == 段起点。
3. 预算计数:3 步后 `budget_decision_rollouts=120(+120 起点)`、`budget_obs_rollouts=120`。

## 八、Phase 16 定稿(2026-10-09,`phase16_directives.md` §二;在以上基础上改四处,其余不动)

| 处 | 原 | 改为 | 依据 |
|---|---|---|---|
| 段末判决的参照 | 缓存的段起点 k=3 | **新鲜重测的起点 k=3**(`seg_d_fresh` 作判决,`seg_d` 只记录) | Phase 15 k-sweep:参照缓存致命(SSB 0.52、SearchQA 0.54–0.56) |
| 段末失败 | 整段回滚到 S0 | **先归因**:C1、C2 各测 k=3(`segment_eval/attr_c1`, `attr_c2`),回滚到 {S0, C1, C2} 中 k=3 均值最高者;只把最好者**之后**的 op 进 buffer(`rejected_by=segment_attr`) | Bseg43 回滚段盲收分 0.300 / 0.250 / 0.175,坏的是第 3 步 |
| 早停 | 无 | 某步 k=1 比段起点的 k=1 分掉 **≥ `seg_early_stop_tasks`=8 题**即回滚到上一步、本段从该步重新算(只当保险丝;§一.2 回放里 T=8 若一次也没正确触发则 `=0` 关掉) | null 下两次 40×1 之差 SD ≈ 4 题:T=8 虚警 ≈3%/步 |
| 参照重测(所有后续臂) | 逐步臂参照 = 缓存分 | **每步把当前状态在 selection 上再采 1 次**(`ref_retest=1`,+40 次/步),逐步 gate 与 seg 的 `stepwise_would_accept_vs_prev` 都用新鲜分;缓存分并列记录 | 同上 |

预算记账:段末成功 = 候选 k=3 + 起点新鲜 k=3 = 240;段末失败 = 240 + 归因 240 = 480;逐步臂 3 步 = 120(+ 参照重测 120 = 240)。报均摊到每步的数。
限定:归因只分得出灾难级(−10pp 级)坏步,分不出 −2pp 级;buffer 不改上游(被拒 op 一步后永久消失,两臂共有)。
实现:`scripts_ours/patch_seg_gate_v2.py` 打在 `runs/x14/repo_bseg`(配置项 `evaluation.seg_gate_m`、`evaluation.seg_early_stop_tasks`、`evaluation.ref_retest`、`optimizer.learning_rate`=edit_budget);`seg_gate_m=0 & ref_retest=1` 即"逐步 + 参照重测"臂(edit_budget=12 对照臂用它)。
