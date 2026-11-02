#!/usr/bin/env python3
"""SkillCome-lite(E4;phase17 §四):每道训练题采 N 条轨迹(gradient.contrast_samples,默认 0=关),按题分成功/失败;
有成有败的题 → 对比反思(新 analyst:先找成功与失败轨迹的关键分歧,再提通用 edit);全败的题 → 原 error analyst(第 1 条轨迹);全成的题 → 原 success analyst。
memory 不做。验证侧不动(原版 gate)。打在 runs/x17/repo_sc(= repo_sandbox 的副本,未打 seg-gate 补丁)。"""
import sys, shutil, os
R = "/remote-home/ziyesong/SkillTriage/runs/x17/repo_sc/skillopt"
T = f"{R}/engine/trainer.py"; G = f"{R}/gradient/reflect.py"; B = f"{R}/envs/base.py"; C = f"{R}/config.py"
files = {k: open(k).read() for k in (T, G, B, C)}
if "skillcome-lite" in files[T]: print("已打过"); sys.exit(0)
for k in files: shutil.copy2(k, k + ".orig")
def rep(k, old, new, count=1):
    assert files[k].count(old) == count, f"{os.path.basename(k)} 锚点命中 {files[k].count(old)} 次(期望 {count}):\n{old[:120]}"; files[k] = files[k].replace(old, new)
# ── config:新键 ──
rep(C, '    "evaluation.seg_gate_m": "seg_gate_m",', '    "evaluation.seg_gate_m": "seg_gate_m",\n    "gradient.contrast_samples": "contrast_samples",') if '"evaluation.seg_gate_m": "seg_gate_m",' in files[C] else None
if '"gradient.contrast_samples"' not in files[C]:
    # 找一个 gradient.* 的键作锚
    import re
    m = re.search(r'    "gradient\.[a-z_]+": "[a-z_]+",\n', files[C]); assert m, "config 里没找到 gradient.* 键"
    files[C] = files[C][:m.end()] + '    "gradient.contrast_samples": "contrast_samples",\n' + files[C][m.end():]
# ── trainer:多采样 + 分组 ──
rep(T, '''                    rollout_results = adapter.rollout(
                        train_env, current_skill, rollout_dir,
                        use_eval_feedback=True,
                    )
                    r_hard, r_soft = compute_score(rollout_results)''', '''                    rollout_results = adapter.rollout(
                        train_env, current_skill, rollout_dir,
                        use_eval_feedback=True,
                    )
                    # ── skillcome-lite(E4):每题再采 N−1 条轨迹,按题分成功/失败,给对比反思 ──
                    contrast_n = int(cfg.get("contrast_samples", 0) or 0); contrast_items = None; reflect_results = rollout_results
                    if contrast_n > 1:
                        samples = [(rollout_dir, rollout_results)]
                        for _si in range(2, contrast_n + 1):
                            _sd = f"{rollout_dir}_s{_si}"; samples.append((_sd, adapter.rollout(train_env, current_skill, _sd, use_eval_feedback=True)))
                        by_id: dict = {}
                        for _sd, _res in samples:
                            for _r in _res:
                                by_id.setdefault(str(_r["id"]), []).append((_sd, _r))
                        contrast_items = []; only_fail = []; only_succ = []
                        for _tid, _lst in by_id.items():
                            _ok = [(d, r) for d, r in _lst if r.get("hard")]; _bad = [(d, r) for d, r in _lst if not r.get("hard")]
                            if _ok and _bad:
                                _d_ok, _r_ok = _ok[0]; _d_bad, _r_bad = _bad[0]
                                contrast_items.append(dict(_r_bad, contrast_success_pred_dir=os.path.join(_d_ok, "predictions"), contrast_fail_pred_dir=os.path.join(_d_bad, "predictions"),
                                                           contrast_pass_rate=f"{len(_ok)}/{len(_lst)}", contrast_success_answer=str(_r_ok.get("predicted_answer", "")), contrast_fail_answer=str(_r_bad.get("predicted_answer", ""))))
                            elif _bad: only_fail.append(_lst[0][1])
                            else: only_succ.append(_lst[0][1])
                        reflect_results = only_fail + only_succ   # 原 analyst 只看全败 / 全成的题(各取第 1 条轨迹)
                        _pr = sum(float(r.get("hard", 0)) for _, res in samples for r in res) / max(sum(len(res) for _, res in samples), 1)
                        print(f"    [contrast] {contrast_n} 条/题:有成有败 {len(contrast_items)} 题,全败 {len(only_fail)},全成 {len(only_succ)};pass@1 均值 {_pr:.4f}")
                        step_rec["contrast"] = dict(samples=contrast_n, mixed=len(contrast_items), all_fail=len(only_fail), all_succ=len(only_succ), pass1_mean=round(_pr, 4))
                    r_hard, r_soft = compute_score(rollout_results)''')
rep(T, '''                    raw_patches = adapter.reflect(
                        rollout_results, current_skill, batch_dir,
                        prediction_dir=pred_dir, patches_dir=patches_dir,
                        random_seed=batch_seed,
                        step_buffer_context=step_buffer_context,
                        meta_skill_context=active_meta_skill,
                    )''', '''                    raw_patches = adapter.reflect(
                        reflect_results, current_skill, batch_dir,
                        prediction_dir=pred_dir, patches_dir=patches_dir,
                        random_seed=batch_seed,
                        step_buffer_context=step_buffer_context,
                        meta_skill_context=active_meta_skill,
                        contrast_items=contrast_items,
                    )''')
# ── base adapter:透传 ──
rep(B, '''            step_buffer_context=kwargs.get("step_buffer_context", ""),
            meta_skill_context=kwargs.get("meta_skill_context", ""),
            update_mode=getattr(self, "_cfg", {}).get("skill_update_mode", "patch"),
        )''', '''            step_buffer_context=kwargs.get("step_buffer_context", ""),
            meta_skill_context=kwargs.get("meta_skill_context", ""),
            update_mode=getattr(self, "_cfg", {}).get("skill_update_mode", "patch"),
            contrast_items=kwargs.get("contrast_items"),
            contrast_system=self._load_env_prompt("analyst_contrast"),
        )''')
# ── reflect:对比 analyst ──
rep(G, '''def _split_minibatches(items: list, batch_size: int) -> list[list]:''', '''def fmt_contrast_trajectories(items: list[dict]) -> str:
    """skillcome-lite:每题一对轨迹(一成一败),给对比 analyst。"""
    parts = []
    for idx, item in enumerate(items, 1):
        tid = str(item["id"]); texts = []
        for lab, key in (("SUCCESSFUL", "contrast_success_pred_dir"), ("FAILED", "contrast_fail_pred_dir")):
            cp = os.path.join(item.get(key, ""), tid, "conversation.json")
            if not os.path.exists(cp): continue
            with open(cp) as f: conv = json.load(f)
            texts.append(f"#### {lab} trajectory\\n" + fmt_trajectory(conv))
        if len(texts) < 2: continue
        header = (f"### Item {idx} (id={tid})\\nTask: {item.get('task_description', item.get('question', ''))}\\n"
                  f"Pass rate over samples: {item.get('contrast_pass_rate', '?')}\\n"
                  f"Successful answer: {item.get('contrast_success_answer', '')}\\nFailed answer: {item.get('contrast_fail_answer', '')}\\n")
        ref = str(item.get("reference_text") or "").strip()
        if ref: header += f"\\n#### Hidden Reference\\n{ref}\\n"
        parts.append(header + "\\n" + "\\n\\n".join(texts))
    return "\\n\\n---\\n\\n".join(parts)


def run_contrast_analyst_minibatch(skill_content: str, items: list[dict], edit_budget: int = 4, *, system_prompt: str | None = None,
                                   step_buffer_context: str = "", meta_skill_context: str = "", update_mode: str = "patch") -> dict | None:
    """skillcome-lite:同一题的成功 vs 失败轨迹对比反思 → edits(source_type="contrast",归一化时按 failure 处理)。"""
    mode = normalize_update_mode(update_mode)
    actual_system = _resolve_prompt(system_prompt, "analyst_contrast", mode)
    trajectories_text = fmt_contrast_trajectories(items)
    if not trajectories_text.strip(): return None
    user = f"## Current Skill\\n{skill_content}\\n\\n## {payload_label(mode, title=True)} Budget\\nProduce at most L={edit_budget} {payload_label(mode)}.\\n\\n"
    if step_buffer_context.strip(): user += f"## Previous Steps in This Epoch\\n{step_buffer_context}\\n\\n"
    optimizer_ctx = format_meta_skill_context(meta_skill_context)
    if optimizer_ctx: user += optimizer_ctx + "\\n\\n"
    user += f"## Contrast Pairs ({len(items)} items, each with one successful and one failed trajectory on the same question)\\n{trajectories_text}"
    try:
        response, _ = chat_optimizer(system=actual_system, user=user, max_completion_tokens=16384, retries=3, stage="analyst")
        result = extract_json(response)
        if result and "patch" in result:
            result["source_type"] = "contrast"; truncate_payload(result["patch"], edit_budget, mode); return result
    except Exception:  # noqa: BLE001
        traceback.print_exc()
    return None


def _split_minibatches(items: list, batch_size: int) -> list[list]:''')
rep(G, '''    skill_aware_reflection: bool | None = None,
    skill_aware_appendix_source: str | None = None,
) -> list[dict | None]:
    """Full minibatch reflect stage: group → parallel optimizer calls → patches.''', '''    skill_aware_reflection: bool | None = None,
    skill_aware_appendix_source: str | None = None,
    contrast_items: list[dict] | None = None,
    contrast_system: str | None = None,
) -> list[dict | None]:
    """Full minibatch reflect stage: group → parallel optimizer calls → patches.''')
rep(G, '''    # Run all pending minibatches in parallel
    all_pending = (
        [("fail", idx, batch) for idx, batch in pending_fail]
        + [("succ", idx, batch) for idx, batch in pending_succ]
    )''', '''    # skillcome-lite:对比组
    pending_con: list[tuple[int, list[dict]]] = []
    if contrast_items:
        con_batches = _split_minibatches(_shuffle_for_minibatch(list(contrast_items), None if random_seed is None else random_seed + 2), minibatch_size)
        for idx, batch in enumerate(con_batches):
            path = os.path.join(patches_dir, f"minibatch_contrast_{idx:03d}.json")
            if os.path.exists(path):
                with open(path) as f: raw_patches.append(json.load(f))
            else: pending_con.append((idx, batch))
        print(f"    [2/6 REFLECT contrast] {len(contrast_items)} items → {len(con_batches)} groups")
    def _do_con(idx: int, batch: list[dict]) -> tuple[str, dict | None]:
        patch = run_contrast_analyst_minibatch(skill_content, batch, edit_budget=edit_budget, system_prompt=contrast_system,
                                               step_buffer_context=step_buffer_context, meta_skill_context=meta_skill_context, update_mode=update_mode)
        return f"minibatch_contrast_{idx:03d}", patch

    # Run all pending minibatches in parallel
    all_pending = (
        [("fail", idx, batch) for idx, batch in pending_fail]
        + [("succ", idx, batch) for idx, batch in pending_succ]
        + [("con", idx, batch) for idx, batch in pending_con]
    )''')
rep(G, '''            if kind == "fail":
                futs[ex.submit(_do_fail, idx, batch)] = (kind, idx, len(batch))
            else:
                futs[ex.submit(_do_succ, idx, batch)] = (kind, idx, len(batch))''', '''            if kind == "fail":
                futs[ex.submit(_do_fail, idx, batch)] = (kind, idx, len(batch))
            elif kind == "con":
                futs[ex.submit(_do_con, idx, batch)] = (kind, idx, len(batch))
            else:
                futs[ex.submit(_do_succ, idx, batch)] = (kind, idx, len(batch))''')
for k, v in files.items(): open(k, "w").write(v)
# ── prompt ──
P = """You are an expert analysis agent for question answering tasks.

You will be given MULTIPLE items from a single minibatch. For EACH item the SAME question was attempted several times
with the SAME skill document; you see one SUCCESSFUL trajectory (exact match with the gold answer) and one FAILED
trajectory, plus the pass rate over all samples. The current skill document is also given.

Your job: for each item, first find the KEY DIVERGENCE — the specific decision, reasoning step, evidence use or
formatting choice where the successful trajectory did something the failed one did not (or vice versa). Then look
across the batch for divergences that repeat, and propose a concise set of skill edits that would make the agent take
the successful path reliably.

## Failure Type Categories
- **rule_missing**: the skill lacks a rule that would have forced the successful behaviour
- **rule_wrong**: an existing skill rule pushed the agent toward the failed behaviour
- **rule_ignored**: the skill has the right rule but it is not salient enough; the agent follows it only sometimes
- **answer_format**: both found the information; only the final formatting differed
- **other**: none of the above

## Analysis Process
1. For each item, compare the two trajectories step by step; name the key divergence in one sentence.
2. Classify it; note whether the gold answer was reachable from evidence both trajectories saw.
3. Across items, identify the divergences that recur — those are the patterns worth a rule.
4. Propose edits that address recurring patterns, not single items; edits must be generalizable; do not hardcode question-specific values.
5. Only patch gaps in the skill — do not duplicate existing content.

You will be told the maximum number of edits (the budget L). Produce AT MOST L edits, focusing on the highest-impact patterns.

Respond ONLY with a valid JSON object (no markdown fences, no extra text):
{
  "batch_size": <number of items analysed>,
  "failure_summary": [
    {"failure_type": "<type>", "count": <int>, "description": "<one-line key divergence>"}
  ],
  "patch": {
    "reasoning": "<why these edits turn the failed path into the successful one>",
    "edits": [
      {"op": "append",       "content": "<markdown to add at end of skill>"},
      {"op": "insert_after", "target": "<exact heading/text to insert after>", "content": "<markdown>"},
      {"op": "replace",      "target": "<exact text to replace>",              "content": "<replacement>"},
      {"op": "delete",       "target": "<exact text to remove>"}
    ]
  }
}
Only include edits that are needed. "edits" can be an empty list if no patch is warranted.
"""
for d in (f"{R}/envs/searchqa/prompts", f"{R}/prompts"): open(f"{d}/analyst_contrast.md", "w").write(P)
import ast
for k in (T, G, B, C): ast.parse(open(k).read())
print("skillcome-lite 补丁已打进 runs/x17/repo_sc;语法通过")
