#!/usr/bin/env python3
"""把段式闸门(phase13_seg_gate_spec.md + Phase 14 4 条修订)打进 runs/x14/repo_bseg 的 trainer.py / config.py。
全部改动由 cfg['seg_gate_m'] > 0 门控;=0 时与上游同行为。锚点唯一命中,否则报错。"""
import re, sys, shutil
R = "/remote-home/ziyesong/SkillTriage/runs/x14/repo_bseg/skillopt"
T = f"{R}/engine/trainer.py"; C = f"{R}/config.py"
s = open(T).read()
if "SkillTriage seg-gate" in s: print("已打过补丁"); sys.exit(0)
shutil.copy2(T, T + ".orig"); shutil.copy2(C, C + ".orig")
def rep(old, new, count=1):
    global s
    assert s.count(old) == count, f"锚点命中 {s.count(old)} 次(期望 {count}):\n{old[:120]}"
    s = s.replace(old, new)
# ── 0. 模块级 helper ──
rep("def _save_history(out_root: str, history: list[dict]) -> None:", '''# ── SkillTriage seg-gate helpers(Phase 13 spec + Phase 14 修订)──────────────
def _load_seg_state(out_root: str):
    p = os.path.join(out_root, "seg_state.json")
    if os.path.exists(p):
        with open(p) as f:
            return json.load(f)
    return None


def _save_seg_state(out_root: str, st: dict) -> None:
    with open(os.path.join(out_root, "seg_state.json"), "w") as f:
        json.dump(st, f, ensure_ascii=False, indent=1)


def _seg_rates(results: list) -> dict:
    out = {}
    for r in results:
        tid = str(r.id if hasattr(r, "id") else r.get("id"))
        out[tid] = float(r.hard if hasattr(r, "hard") else r.get("hard", 0))
    return out


def _seg_k3(adapter, env, skill: str, out_dir: str, k: int = 3) -> dict:
    """同一份 skill 在 selection 集上跑 k 次(各自目录,resume 安全),返回 {task: 通过率}"""
    acc: dict = {}
    for i in range(1, k + 1):
        res = adapter.rollout(env, skill, os.path.join(out_dir, f"k{i}"))
        for t, h in _seg_rates(res).items():
            acc.setdefault(t, []).append(h)
    return {t: sum(v) / len(v) for t, v in acc.items()}


def _seg_d(a: dict, b: dict) -> float:
    """配对差 mean_over_tasks(a − b),只用两侧都有的题"""
    com = [t for t in a if t in b]
    return (sum(a[t] - b[t] for t in com) / len(com)) if com else 0.0


def _seg_mean(a: dict) -> float:
    return (sum(a.values()) / len(a)) if a else 0.0


def _seg_log_slow(out_root: str, epoch: int, step: int, last_action, slow_result: dict, skill: str) -> None:
    """Phase 14 修订 1.2:slow update 逐次留痕"""
    import hashlib
    content = str((slow_result or {}).get("slow_update_content", "") or "")
    with open(os.path.join(out_root, "slow_update_log.jsonl"), "a") as f:
        f.write(json.dumps({"epoch": epoch, "step": step, "last_step_action": last_action,
                            "slow_action": (slow_result or {}).get("action"), "content_bytes": len(content.encode()),
                            "content_md5": hashlib.md5(content.encode()).hexdigest()[:12] if content else None,
                            "skill_bytes_after": len(skill.encode())}, ensure_ascii=False) + "\\n")


def _save_history(out_root: str, history: list[dict]) -> None:''')
# ── 1. 状态初始化(接在 selection cache 前)──
rep('''        # ── Selection cache ──────────────────────────────────────────────
        sel_cache: dict[str, tuple[float, float]] = {}''', '''        # ── SkillTriage seg-gate 状态(seg_gate_m=0 → 全部旁路)──
        seg_m = int(cfg.get("seg_gate_m", 0) or 0)
        seg_state = _load_seg_state(out_root) if seg_m > 0 else None
        if seg_m > 0:
            print(f"  [seg-gate] m={seg_m}(前 m-1 步盲收,段末 40×k=3 配对 d>0;起点另测 k=3 作观测)")

        # ── Selection cache ──────────────────────────────────────────────
        sel_cache: dict[str, tuple[float, float]] = {}''')
# ── 2. 每步开头置空回滚 edit 列表 ──
rep('''                step_rec: dict = {
                    "step": global_step,
                    "epoch": epoch,
                    "step_in_epoch": step_in_epoch,
                    "timing": {},
                    "tokens": {},
                }''', '''                step_rec: dict = {
                    "step": global_step,
                    "epoch": epoch,
                    "step_in_epoch": step_in_epoch,
                    "timing": {},
                    "tokens": {},
                }
                seg_rollback_edits = None   # seg-gate:回滚时整段的 edit''')
# ── 3. 逐步 gate 只在非 seg 模式下判决 ──
rep('''                    leading_words=leading_words,
                ) if use_gate else None
                cand_gate_score = select_gate_score(''', '''                    leading_words=leading_words,
                ) if (use_gate and seg_m <= 0) else None
                cand_gate_score = select_gate_score(''')
# ── 4. seg 判决块(接在 force-accept 块之后、gate_metric 记录之前)──
rep('''                step_rec["gate_metric"] = gate_metric
                step_rec["candidate_gate_score"] = cand_gate_score
                step_rec["action"] = gate.action''', '''                if seg_m > 0:
                    # ── SkillTriage seg-gate(spec §一;修订 1.1 起点另测)──
                    seg_id = (global_step - 1) // seg_m + 1
                    seg_pos = (global_step - 1) % seg_m + 1
                    seg_env, _seg_n = _build_eval_env(split="valid_seen", env_num=cfg["sel_env_num"], seed=seed)
                    seg_dir = os.path.join(step_dir, "segment_eval")
                    if seg_pos == 1 or seg_state is None or "start_skill" not in seg_state:
                        reuse = seg_state is not None and seg_state.get("start_skill") == current_skill and seg_state.get("start_k3")
                        seg_state = {
                            "seg_id": seg_id, "start_step": global_step, "start_skill": current_skill,
                            "start_score": current_score, "pending_edits": [],
                            "start_k3": seg_state.get("start_k3") if reuse else None,
                            "obs_rollouts": (seg_state or {}).get("obs_rollouts", 0),
                            "decision_rollouts": (seg_state or {}).get("decision_rollouts", 0),
                            "fresh_rollouts": (seg_state or {}).get("fresh_rollouts", 0),
                        }
                        if seg_state["start_k3"] is None:      # 段 1(或起点文本被 slow update 改过):起点判决分,缓存
                            seg_state["start_k3"] = _seg_k3(adapter, seg_env, current_skill, os.path.join(seg_dir, "start_cached"))
                            seg_state["decision_rollouts"] += 3 * _seg_n
                        # 修订 1.1:每段起点另测一次(只观测,不判决)
                        seg_state["start_k3_fresh"] = _seg_k3(adapter, seg_env, current_skill, os.path.join(seg_dir, "start_fresh"))
                        seg_state["fresh_rollouts"] += 3 * _seg_n
                        _save_seg_state(out_root, seg_state)
                    seg_state["obs_rollouts"] += _seg_n
                    step_rec["seg_id"] = seg_id
                    step_rec["seg_pos"] = seg_pos
                    step_rec["stepwise_would_accept_vs_prev"] = bool(cand_gate_score > current_score)
                    step_rec["stepwise_would_accept_vs_segstart"] = bool(cand_gate_score > float(seg_state["start_score"]))
                    seg_state["pending_edits"].append({
                        "step": global_step, "score": cand_gate_score,
                        "edits": [short_item_summary(item, update_mode) for item in ranked_items if isinstance(item, dict)],
                    })
                    if seg_pos < seg_m:
                        gate = GateResult(action="blind_accept", current_skill=candidate_skill, current_score=cand_gate_score,
                                          best_skill=best_skill, best_score=best_score, best_step=best_step)
                        print(f"    [seg-gate] 段 {seg_id} 第 {seg_pos}/{seg_m} 步:盲收(40×1 分 {cand_hard:.4f} 只记录)")
                    else:
                        cand_k3 = _seg_k3(adapter, seg_env, candidate_skill, os.path.join(seg_dir, "cand"))
                        seg_state["decision_rollouts"] += 3 * _seg_n
                        d = _seg_d(cand_k3, seg_state["start_k3"])
                        d_fresh = _seg_d(cand_k3, seg_state.get("start_k3_fresh") or seg_state["start_k3"])
                        keep = d > 0
                        step_rec["seg_start_k3"] = round(_seg_mean(seg_state["start_k3"]), 4)
                        step_rec["seg_cand_k3"] = round(_seg_mean(cand_k3), 4)
                        step_rec["seg_d"] = round(d, 4)
                        step_rec["seg_start_k3_fresh"] = round(_seg_mean(seg_state.get("start_k3_fresh") or {}), 4)
                        step_rec["seg_d_fresh"] = round(d_fresh, 4)
                        step_rec["decision_if_fresh"] = "seg_keep" if d_fresh > 0 else "seg_rollback"
                        step_rec["seg_tie"] = bool(d == 0)
                        with open(os.path.join(seg_dir, "decision.json"), "w") as f:
                            json.dump({"seg_id": seg_id, "start_step": seg_state["start_step"], "d": d, "d_fresh": d_fresh,
                                       "decision": "seg_keep" if keep else "seg_rollback", "cand_k3": cand_k3,
                                       "start_k3": seg_state["start_k3"], "start_k3_fresh": seg_state.get("start_k3_fresh")}, f, ensure_ascii=False, indent=1)
                        if keep:
                            gate = GateResult(action="seg_keep", current_skill=candidate_skill, current_score=cand_gate_score,
                                              best_skill=candidate_skill, best_score=cand_gate_score, best_step=global_step)
                            next_start_k3 = cand_k3
                        else:
                            gate = GateResult(action="seg_rollback", current_skill=seg_state["start_skill"], current_score=float(seg_state["start_score"]),
                                              best_skill=best_skill, best_score=best_score, best_step=best_step)
                            seg_rollback_edits = [e for p in seg_state["pending_edits"] for e in p["edits"]]
                            next_start_k3 = seg_state["start_k3"]
                        print(f"    [seg-gate] 段 {seg_id} 段末:cand k3={step_rec['seg_cand_k3']:.4f} start k3={step_rec['seg_start_k3']:.4f} "
                              f"d={d:+.4f} → {'KEEP' if keep else 'ROLLBACK'}(fresh d={d_fresh:+.4f} → {step_rec['decision_if_fresh']})")
                        seg_state = {"start_k3": next_start_k3, "start_skill": gate.current_skill, "pending_edits": [],
                                     "obs_rollouts": seg_state["obs_rollouts"], "decision_rollouts": seg_state["decision_rollouts"], "fresh_rollouts": seg_state["fresh_rollouts"]}
                    step_rec["budget_obs_rollouts"] = seg_state["obs_rollouts"]
                    step_rec["budget_decision_rollouts"] = seg_state["decision_rollouts"]
                    step_rec["budget_fresh_rollouts"] = seg_state["fresh_rollouts"]
                    _save_seg_state(out_root, seg_state)
                step_rec["gate_metric"] = gate_metric
                step_rec["candidate_gate_score"] = cand_gate_score
                step_rec["action"] = gate.action''')
# ── 5. origin 更新集合加入 seg 动作 ──
rep('''                if gate.action in {"accept", "accept_new_best", "force_accept"}:
                    current_origin = f"step_{global_step:04d}"''', '''                if gate.action in {"accept", "accept_new_best", "force_accept", "blind_accept", "seg_keep"}:
                    current_origin = f"step_{global_step:04d}"
                elif gate.action == "seg_rollback":
                    current_origin = f"seg_rollback_to_step_{int(seg_state.get('start_step', 0) or 0):04d}" if seg_state and seg_state.get("start_step") else current_origin''')
# ── 6. 打印 ──
rep('''                elif gate.action == "force_accept":
                    print(
                        f"    [6/6 EVALUATE] FORCE-ACCEPT (gate disabled) "''', '''                elif gate.action in {"blind_accept", "seg_keep", "seg_rollback"}:
                    print(f"    [6/6 EVALUATE] {gate.action.upper()} {score_label}")
                elif gate.action == "force_accept":
                    print(
                        f"    [6/6 EVALUATE] FORCE-ACCEPT (gate disabled) "''')
# ── 7. rejection buffer:回滚整段进 buffer,标 rejected_by ──
rep('''                    buf_entry["score_before"] = current_score
                    buf_entry["score_after"] = cand_gate_score
                    buf_entry["rejected_edits"] = rejected_edits

                step_buffer.append(buf_entry)''', '''                    buf_entry["score_before"] = current_score
                    buf_entry["score_after"] = cand_gate_score
                    buf_entry["rejected_edits"] = rejected_edits
                    buf_entry["rejected_by"] = "gate"
                if action == "seg_rollback" and seg_rollback_edits:
                    buf_entry["score_before"] = current_score
                    buf_entry["score_after"] = cand_gate_score
                    buf_entry["rejected_edits"] = seg_rollback_edits
                    buf_entry["rejected_by"] = "segment"

                step_buffer.append(buf_entry)''')
# ── 8. slow update 留痕(修订 1.2)──
rep('''                    # 5. Save
                    with open(slow_done_path, "w") as f:
                        json.dump(slow_result, f, indent=2, ensure_ascii=False)''', '''                    # 5. Save
                    with open(slow_done_path, "w") as f:
                        json.dump(slow_result, f, indent=2, ensure_ascii=False)
                    if seg_m > 0:
                        _seg_log_slow(out_root, epoch, global_step, history[-1].get("action") if history else None, slow_result, current_skill)''')
open(T, "w").write(s)
c = open(C).read()
old = '    "evaluation.sel_env_num": "sel_env_num",'
assert c.count(old) == 1; c = c.replace(old, old + '\n    "evaluation.seg_gate_m": "seg_gate_m",')
open(C, "w").write(c)
import ast; ast.parse(s); ast.parse(c)
print("seg-gate 补丁已打进 repo_bseg(trainer.py + config.py),语法通过")
