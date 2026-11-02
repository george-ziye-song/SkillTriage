#!/usr/bin/env python3
"""seg-gate v2(Phase 16 定稿):新鲜起点判决 / 失败归因 / 早停 / 参照重测。打在已打过 v1 的 runs/x14/repo_bseg。"""
import sys, shutil
R = "/remote-home/ziyesong/SkillTriage/runs/x14/repo_bseg/skillopt"; T = f"{R}/engine/trainer.py"; C = f"{R}/config.py"
s = open(T).read()
if "seg-gate v2" in s: print("已打过 v2"); sys.exit(0)
shutil.copy2(T, T + ".v1"); shutil.copy2(C, C + ".v1")
def rep(old, new, count=1):
    global s; assert s.count(old) == count, f"锚点命中 {s.count(old)} 次(期望 {count}):\n{old[:100]}"; s = s.replace(old, new)
# 0) 每步变量
rep("                seg_rollback_edits = None   # seg-gate:回滚时整段的 edit",
    "                seg_rollback_edits = None   # seg-gate:回滚时整段的 edit\n                seg_rollback_by = None")
# 1) 参照重测(两种模式都用)
rep('''                step_rec["selection_hard"] = cand_hard
                step_rec["selection_soft"] = cand_soft

                gate = evaluate_gate(
                    candidate_skill=candidate_skill,
                    cand_hard=cand_hard,
                    current_skill=current_skill,
                    current_score=current_score,''', '''                step_rec["selection_hard"] = cand_hard
                step_rec["selection_soft"] = cand_soft

                # ── SkillTriage 参照重测(Phase 16):每步把当前状态在 selection 上再采 1 次,用新鲜分作参照 ──
                ref_retest = int(cfg.get("ref_retest", 0) or 0)
                ref_fresh_hard = None
                if ref_retest:
                    ref_env, ref_n = _build_eval_env(split="valid_seen", env_num=cfg["sel_env_num"], seed=seed)
                    ref_results = adapter.rollout(ref_env, current_skill, os.path.join(step_dir, "ref_retest"))
                    ref_fresh_hard, _ref_soft = compute_score(ref_results)
                    step_rec["ref_cached_score"] = current_score
                    step_rec["ref_fresh_hard"] = ref_fresh_hard
                    print(f"    [ref-retest] 当前状态新鲜 {ref_n}×1 = {ref_fresh_hard:.4f}(缓存 {current_score:.4f})")
                gate_ref_score = ref_fresh_hard if ref_fresh_hard is not None else current_score

                gate = evaluate_gate(
                    candidate_skill=candidate_skill,
                    cand_hard=cand_hard,
                    current_skill=current_skill,
                    current_score=gate_ref_score,''')
# 2) 替换整个 seg 块
start = s.index("                if seg_m > 0:\n                    # ── SkillTriage seg-gate(spec §一;修订 1.1 起点另测)──")
end = s.index('                step_rec["gate_metric"] = gate_metric')
new_block = '''                if seg_m > 0:
                    # ── SkillTriage seg-gate v2(Phase 16 定稿:新鲜起点判决 / 失败归因 / 早停 / 参照重测)──
                    seg_T = int(cfg.get("seg_early_stop_tasks", 0) or 0)
                    seg_env, _seg_n = _build_eval_env(split="valid_seen", env_num=cfg["sel_env_num"], seed=seed)
                    seg_dir = os.path.join(step_dir, "segment_eval")
                    if seg_state is None or "start_skill" not in seg_state or seg_state.get("pos", 0) >= seg_m or seg_state.get("restart"):
                        prev = seg_state or {}
                        seg_state = {"seg_id": int(prev.get("seg_id", 0)) + 1, "start_step": global_step, "start_skill": current_skill, "start_score": current_score,
                                     "start_k1_fresh": ref_fresh_hard if ref_fresh_hard is not None else current_score, "pos": 0, "pending": [],
                                     "start_k3_cached": prev.get("next_start_k3"), "obs_rollouts": prev.get("obs_rollouts", 0), "decision_rollouts": prev.get("decision_rollouts", 0),
                                     "fresh_rollouts": prev.get("fresh_rollouts", 0), "attr_rollouts": prev.get("attr_rollouts", 0), "restart": False}
                        seg_state["start_k3_fresh"] = _seg_k3(adapter, seg_env, current_skill, os.path.join(seg_dir, "start_fresh")); seg_state["fresh_rollouts"] += 3 * _seg_n
                        if seg_state["start_k3_cached"] is None: seg_state["start_k3_cached"] = seg_state["start_k3_fresh"]
                        _save_seg_state(out_root, seg_state)
                    seg_state["pos"] += 1; seg_pos = seg_state["pos"]; seg_id = seg_state["seg_id"]; seg_state["obs_rollouts"] += _seg_n
                    step_rec["seg_id"] = seg_id; step_rec["seg_pos"] = seg_pos
                    step_rec["stepwise_would_accept_vs_prev"] = bool(cand_gate_score > gate_ref_score)
                    step_rec["stepwise_would_accept_vs_segstart"] = bool(cand_gate_score > float(seg_state["start_k1_fresh"]))
                    seg_state["pending"].append({"step": global_step, "score": cand_gate_score, "skill_path": os.path.join(step_dir, "candidate_skill.md"),
                                                 "edits": [short_item_summary(item, update_mode) for item in ranked_items if isinstance(item, dict)]})
                    drop_tasks = int(round((float(seg_state["start_k1_fresh"]) - cand_hard) * _seg_n)); step_rec["seg_drop_tasks_vs_start"] = drop_tasks
                    next_k3 = None
                    if seg_T > 0 and drop_tasks >= seg_T:
                        gate = GateResult(action="early_stop_rollback", current_skill=current_skill, current_score=current_score, best_skill=best_skill, best_score=best_score, best_step=best_step)
                        seg_rollback_edits = list(seg_state["pending"][-1]["edits"]); seg_rollback_by = "early_stop"
                        print(f"    [seg-gate] 早停:k1 {cand_hard:.4f} 比段起点 {float(seg_state['start_k1_fresh']):.4f} 掉 {drop_tasks} 题 ≥ {seg_T} → 回滚到上一步,段重启")
                        seg_state = {"next_start_k3": None, "restart": True, "seg_id": seg_id, "obs_rollouts": seg_state["obs_rollouts"], "decision_rollouts": seg_state["decision_rollouts"], "fresh_rollouts": seg_state["fresh_rollouts"], "attr_rollouts": seg_state["attr_rollouts"]}
                    elif seg_pos < seg_m:
                        gate = GateResult(action="blind_accept", current_skill=candidate_skill, current_score=cand_gate_score, best_skill=best_skill, best_score=best_score, best_step=best_step)
                        print(f"    [seg-gate] 段 {seg_id} 第 {seg_pos}/{seg_m} 步:盲收({_seg_n}×1 分 {cand_hard:.4f} 只记录;比段起点掉 {drop_tasks} 题)")
                    else:
                        cand_k3 = _seg_k3(adapter, seg_env, candidate_skill, os.path.join(seg_dir, "cand")); seg_state["decision_rollouts"] += 3 * _seg_n
                        d_cached = _seg_d(cand_k3, seg_state["start_k3_cached"]); d_fresh = _seg_d(cand_k3, seg_state["start_k3_fresh"]); keep = d_fresh > 0
                        step_rec.update(seg_start_k3=round(_seg_mean(seg_state["start_k3_cached"]), 4), seg_start_k3_fresh=round(_seg_mean(seg_state["start_k3_fresh"]), 4), seg_cand_k3=round(_seg_mean(cand_k3), 4),
                                        seg_d=round(d_cached, 4), seg_d_fresh=round(d_fresh, 4), seg_tie=bool(d_fresh == 0), decision_if_cached="seg_keep" if d_cached > 0 else "seg_rollback")
                        dec = {"seg_id": seg_id, "start_step": seg_state["start_step"], "d_cached": d_cached, "d_fresh": d_fresh, "decision": "seg_keep" if keep else "seg_rollback",
                               "cand_k3": cand_k3, "start_k3_cached": seg_state["start_k3_cached"], "start_k3_fresh": seg_state["start_k3_fresh"]}
                        if keep:
                            gate = GateResult(action="seg_keep", current_skill=candidate_skill, current_score=cand_gate_score, best_skill=candidate_skill, best_score=cand_gate_score, best_step=global_step)
                            next_k3 = cand_k3
                            print(f"    [seg-gate] 段 {seg_id} 段末:cand k3={_seg_mean(cand_k3):.4f} vs 起点新鲜 {_seg_mean(seg_state['start_k3_fresh']):.4f} d_fresh={d_fresh:+.4f} → KEEP(缓存口径 d={d_cached:+.4f})")
                        else:
                            cands_k3 = {"S0": seg_state["start_k3_fresh"]}; skills_map = {"S0": seg_state["start_skill"]}; scores_map = {"S0": float(seg_state["start_score"])}
                            for idx, pe in enumerate(seg_state["pending"][:-1], 1):
                                with open(pe["skill_path"]) as f: sk_txt = f.read()
                                cands_k3[f"C{idx}"] = _seg_k3(adapter, seg_env, sk_txt, os.path.join(seg_dir, f"attr_c{idx}")); skills_map[f"C{idx}"] = sk_txt; scores_map[f"C{idx}"] = pe["score"]; seg_state["attr_rollouts"] += 3 * _seg_n
                            best_name = max(cands_k3, key=lambda n: _seg_mean(cands_k3[n])); best_idx = 0 if best_name == "S0" else int(best_name[1:])
                            dec["attribution"] = {n: round(_seg_mean(v), 4) for n, v in cands_k3.items()}; dec["rollback_to"] = best_name
                            step_rec["seg_attribution"] = dec["attribution"]; step_rec["seg_rollback_to"] = best_name
                            gate = GateResult(action="seg_rollback", current_skill=skills_map[best_name], current_score=scores_map[best_name], best_skill=best_skill, best_score=best_score, best_step=best_step)
                            seg_rollback_edits = [e for pe in seg_state["pending"][best_idx:] for e in pe["edits"]]; seg_rollback_by = "segment_attr"
                            next_k3 = cands_k3[best_name]
                            print(f"    [seg-gate] 段 {seg_id} 段末:d_fresh={d_fresh:+.4f} → 失败;归因 {dec['attribution']} → 回滚到 {best_name}")
                        with open(os.path.join(seg_dir, "decision.json"), "w") as f: json.dump(dec, f, ensure_ascii=False, indent=1)
                        seg_state = {"next_start_k3": next_k3, "restart": True, "seg_id": seg_id, "obs_rollouts": seg_state["obs_rollouts"], "decision_rollouts": seg_state["decision_rollouts"], "fresh_rollouts": seg_state["fresh_rollouts"], "attr_rollouts": seg_state["attr_rollouts"]}
                    for kname in ("obs_rollouts", "decision_rollouts", "fresh_rollouts", "attr_rollouts"): step_rec["budget_" + kname] = seg_state[kname]
                    _save_seg_state(out_root, seg_state)
'''
s = s[:start] + new_block + s[end:]
# 3) buffer:早停 / 归因回滚都进 buffer,标来源
rep('''                if action == "seg_rollback" and seg_rollback_edits:
                    buf_entry["score_before"] = current_score
                    buf_entry["score_after"] = cand_gate_score
                    buf_entry["rejected_edits"] = seg_rollback_edits
                    buf_entry["rejected_by"] = "segment"''', '''                if action in ("seg_rollback", "early_stop_rollback") and seg_rollback_edits:
                    buf_entry["score_before"] = current_score
                    buf_entry["score_after"] = cand_gate_score
                    buf_entry["rejected_edits"] = seg_rollback_edits
                    buf_entry["rejected_by"] = seg_rollback_by or "segment"''')
# 4) 打印与 origin
rep('''                elif gate.action in {"blind_accept", "seg_keep", "seg_rollback"}:''', '''                elif gate.action in {"blind_accept", "seg_keep", "seg_rollback", "early_stop_rollback"}:''')
open(T, "w").write(s)
c = open(C).read(); old = '    "evaluation.seg_gate_m": "seg_gate_m",'
assert c.count(old) == 1; c = c.replace(old, old + '\n    "evaluation.seg_early_stop_tasks": "seg_early_stop_tasks",\n    "evaluation.ref_retest": "ref_retest",'); open(C, "w").write(c)
import ast; ast.parse(s); ast.parse(c); print("seg-gate v2 补丁已打进 repo_bseg;语法通过")
