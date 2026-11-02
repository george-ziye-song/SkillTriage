#!/usr/bin/env python3
"""seg-gate v3(Phase 17 §3.1 最小版 + §3.2 racing):打在 runs/x17/repo_v3(= repo_bseg 的副本,已有 v1+v2)。
配置项:evaluation.verifier_memory(0/1:step_buffer 不随 epoch 清空 + 一行一条的判决账本)、evaluation.verifier_memory_segments(保留最近几段;SSB 6 / SearchQA 10)、
        evaluation.attr_race(0/1:归因比较用 k=4→8→16 racing,S0 同 k 新鲜重测)、evaluation.attr_k_max(默认 16)。"""
import sys, shutil, re
R = "/remote-home/ziyesong/SkillTriage/runs/x17/repo_v3/skillopt"; T = f"{R}/engine/trainer.py"; C = f"{R}/config.py"
s = open(T).read()
if "seg-gate v3" in s: print("已打过 v3"); sys.exit(0)
assert "seg-gate v2" in s, "repo_v3 里不是 v2 版"
shutil.copy2(T, T + ".v2"); shutil.copy2(C, C + ".v2")
def rep(old, new, count=1):
    global s; assert s.count(old) == count, f"锚点命中 {s.count(old)} 次(期望 {count}):\n{old[:120]}"; s = s.replace(old, new)

# ── 0) 模块级帮助函数:op 标题、SE、账本格式化、racing ───────────────────────────────
rep('''def _seg_mean(a: dict) -> float:''', '''# ── seg-gate v3(Phase 17):验证侧记忆 + racing 归因 ─────────────────────────────
import math as _math, re as _re

def _v3_op_title(e: dict) -> str:
    """op 的标题:replace/delete 取被改那节的标题;insert_after/append 取新内容的第一个 markdown 标题;都没有就取内容前 60 字。"""
    op = e.get("op"); tgt = str(e.get("target") or ""); content = str(e.get("content") or "")
    if e.get("title"): return str(e["title"])[:80]
    if op in ("replace", "delete") and tgt.strip(): return tgt.strip().split("\\n")[0][:80]
    m = _re.search(r"^\\s*#{1,6}\\s*(.+?)\\s*$", content, _re.M)
    if m: return m.group(1).strip()[:80]
    return (content.strip().replace("\\n", " ")[:60] or tgt.strip().split("\\n")[0][:60] or "?")

def _v3_paired_se(a: dict, b: dict | None):
    """配对差的 SE = sd(a_i − b_i)/sqrt(n)(b 为空:sd(a_i)/sqrt(n))。a/b = {task: 通过率}"""
    if not a: return None
    if b: com = [t for t in a if t in b]; v = [a[t] - b[t] for t in com]
    else: v = list(a.values())
    n = len(v)
    if n < 2: return None
    m = sum(v) / n; var = sum((x - m) ** 2 for x in v) / (n - 1); return _math.sqrt(var / n)

def _v3_rates_from_results(results) -> dict:
    try: return _seg_rates(results) if results else {}
    except Exception: return {}

def _format_verifier_memory(buffer: list[dict], max_segments: int, steps_per_epoch: int, current_step: int) -> str:
    """v3 账本:harness 写判决,每条 op 一行;永不按 epoch 清空;保留最近 max_segments 段(逐步臂按 3·max_segments 步),attributed-harmful 永久保留。
    failure patterns 只给当前 epoch 的(与原 buffer 一致,作观察)。"""
    if not buffer: return ""
    segs = sorted({e.get("seg_id") for e in buffer if e.get("seg_id") is not None})
    keep_seg = set(segs[-max_segments:]) if segs else set()
    min_step_stepwise = current_step - 3 * max_segments
    lines = ["Verifier ledger of previous edits (written by the harness, newest last). Labels: accepted / rejected / blind-accepted (not yet judged; its segment is still open) / rolled-back / attributed-harmful / undecidable. "
             "Do not re-propose a rolled-back or attributed-harmful edit unless you change it substantively, and say what is different.\\n"]
    n_lines = 0
    for e in buffer:
        for o in e.get("ops", []):
            seg = e.get("seg_id"); lab = o.get("label", "?")
            recent = (seg in keep_seg) if seg is not None else (e["step"] > min_step_stepwise)
            if not recent and lab != "attributed-harmful": continue
            stat = []
            if o.get("d") is not None: stat.append(f"d={o['d']:+.3f}")
            if o.get("se") is not None: stat.append(f"SE={o['se']:.3f}")
            if o.get("k") is not None: stat.append(f"k={o['k']}")
            segtxt = f" | seg {seg}" if seg is not None else ""
            lines.append(f"[step {e['step']}{segtxt}] {o.get('title','?')} — {lab}" + (f" ({', '.join(stat)})" if stat else "")); n_lines += 1
    if n_lines == 0: lines.append("(no judged edits yet)")
    cur_epoch_min = current_step - ((current_step - 1) % max(steps_per_epoch, 1))
    fp = [e for e in buffer if e["step"] >= cur_epoch_min and e.get("failure_patterns")]
    if fp:
        lines.append("\\nFailure patterns observed in recent steps (this epoch):")
        for e in fp:
            for p in e.get("failure_patterns", [])[:3]:
                lines.append(f"  - step {e['step']}: \\"{p['pattern']}\\" (×{p['count']})")
    return "\\n".join(lines)

def _seg_race(adapter, env, out_dir: str, s0_skill: str, cands: dict, n_items: int, k_start: int = 4, k_max: int = 16):
    """§3.2 归因 racing:S0 与各 C_i 同 k 新鲜采样(k=k_start),|d|≥2·SE 则定,否则加采到 2k … 直到 k_max;仍 <2·SE 标 undecidable。
    返回 dict(per={name: dict(d, se, k, undecidable, mean)}, s0_mean, rollouts)。d_i 用 S0 的前 k_i 次 draw 配对(同 k)。"""
    import os as _os
    draws = {"S0": {}}; 
    for n in cands: draws[n] = {}
    def sample(name, skill, k_from, k_to):
        for i in range(k_from + 1, k_to + 1):
            res = adapter.rollout(env, skill, _os.path.join(out_dir, f"race_{name}", f"k{i}"))
            for t, h in _seg_rates(res).items(): draws[name].setdefault(t, []).append(h)
    def mean_k(name, k): return {t: sum(v[:k]) / min(len(v), k) for t, v in draws[name].items() if v}
    k = k_start; rollouts = 0; sample("S0", s0_skill, 0, k); rollouts += k * n_items
    per = {}; open_set = list(cands.keys())
    for n in open_set: sample(n, cands[n], 0, k); rollouts += k * n_items
    while True:
        still = []
        for n in open_set:
            a, b = mean_k(n, k), mean_k("S0", k); d = _seg_d(a, b); se = _v3_paired_se(a, b) or 0.0
            per[n] = dict(d=round(d, 4), se=round(se, 4), k=k, undecidable=bool(abs(d) < 2 * se), mean=round(_seg_mean(a), 4))
            if abs(d) < 2 * se: still.append(n)
        if not still or k >= k_max: break
        k2 = min(k * 2, k_max); sample("S0", s0_skill, k, k2); rollouts += (k2 - k) * n_items
        for n in still: sample(n, cands[n], k, k2); rollouts += (k2 - k) * n_items
        open_set = still; k = k2
    return dict(per=per, s0_mean=round(_seg_mean(mean_k("S0", k_start)), 4), s0_mean_kmax=round(_seg_mean(mean_k("S0", k)), 4), rollouts=rollouts, k_final=k)

def _seg_mean(a: dict) -> float:''')

# ── 1) step_buffer:在 epoch 循环外初始化;有记忆时 epoch 开头不清空;resume 时从 digest 重建 ──
rep('''        global_step = 0
        for epoch in range(1, num_epochs + 1):''', '''        global_step = 0
        verifier_memory = int(cfg.get("verifier_memory", 0) or 0)   # seg-gate v3
        step_buffer: list[dict] = []
        if verifier_memory and resume_from > 1:
            for _st in range(1, resume_from):
                _dp = os.path.join(out_root, "steps", f"step_{_st:04d}", "trajectory_digest.json")
                if os.path.exists(_dp):
                    try: step_buffer.append(json.load(open(_dp)))
                    except Exception: pass
            print(f"  [verifier-memory] resume:从 digest 重建 {len(step_buffer)} 条")
        for epoch in range(1, num_epochs + 1):''')
rep('''            step_buffer: list[dict] = []
            active_meta_skill = (''', '''            if not verifier_memory:
                step_buffer = []
            active_meta_skill = (''')
rep('''                    step_buffer_context = _format_step_buffer(step_buffer)''',
    '''                    step_buffer_context = (_format_verifier_memory(step_buffer, int(cfg.get("verifier_memory_segments", 6) or 6), steps_per_epoch, global_step)
                                           if verifier_memory else _format_step_buffer(step_buffer))''')

# ── 2) 留住 selection / ref 的逐题结果(算 SE) ──
rep('''                if cand_hash in sel_cache:''', '''                sel_results = None   # seg-gate v3:逐题结果用于 SE
                if cand_hash in sel_cache:''')
rep('''                ref_retest = int(cfg.get("ref_retest", 0) or 0)
                ref_fresh_hard = None''', '''                ref_retest = int(cfg.get("ref_retest", 0) or 0)
                ref_fresh_hard = None; ref_results = None''')

# ── 3) 归因:racing 替换固定 k=3 ──
old_attr = '''                            cands_k3 = {"S0": seg_state["start_k3_fresh"]}; skills_map = {"S0": seg_state["start_skill"]}; scores_map = {"S0": float(seg_state["start_score"])}
                            for idx, pe in enumerate(seg_state["pending"][:-1], 1):
                                with open(pe["skill_path"]) as f: sk_txt = f.read()
                                cands_k3[f"C{idx}"] = _seg_k3(adapter, seg_env, sk_txt, os.path.join(seg_dir, f"attr_c{idx}")); skills_map[f"C{idx}"] = sk_txt; scores_map[f"C{idx}"] = pe["score"]; seg_state["attr_rollouts"] += 3 * _seg_n
                            best_name = max(cands_k3, key=lambda n: _seg_mean(cands_k3[n])); best_idx = 0 if best_name == "S0" else int(best_name[1:])
                            dec["attribution"] = {n: round(_seg_mean(v), 4) for n, v in cands_k3.items()}; dec["rollback_to"] = best_name'''
new_attr = '''                            cands_k3 = {"S0": seg_state["start_k3_fresh"]}; skills_map = {"S0": seg_state["start_skill"]}; scores_map = {"S0": float(seg_state["start_score"])}
                            attr_race = int(cfg.get("attr_race", 0) or 0); race = None
                            if attr_race:
                                # seg-gate v3 §3.2:S0 与各 C_i 同 k 新鲜重测,k=4→8→16 racing,|d|<2·SE 到上限标 undecidable;决策仍取点估计最高的前缀
                                race_c = {}
                                for idx, pe in enumerate(seg_state["pending"][:-1], 1):
                                    with open(pe["skill_path"]) as f: sk_txt = f.read()
                                    race_c[f"C{idx}"] = sk_txt; skills_map[f"C{idx}"] = sk_txt; scores_map[f"C{idx}"] = pe["score"]
                                race = _seg_race(adapter, seg_env, seg_dir, seg_state["start_skill"], race_c, _seg_n, k_start=int(cfg.get("attr_k_start", 4) or 4), k_max=int(cfg.get("attr_k_max", 16) or 16))
                                seg_state["attr_rollouts"] += race["rollouts"]
                                best_name = max(["S0"] + list(race_c), key=lambda n: 0.0 if n == "S0" else race["per"][n]["d"]); best_idx = 0 if best_name == "S0" else int(best_name[1:])
                                dec["attribution"] = {"S0": race["s0_mean"], **{n: v["mean"] for n, v in race["per"].items()}}; dec["attribution_race"] = race; dec["rollback_to"] = best_name
                                for n in race_c: cands_k3[n] = None
                                print(f"    [seg-gate v3] racing 归因:k_final={race['k_final']} " + " ".join(f"{n}:d={v['d']:+.4f}±{v['se']:.4f}@k{v['k']}{'(undecidable)' if v['undecidable'] else ''}" for n, v in race["per"].items()) + f" 共 {race['rollouts']} 次")
                            else:
                                for idx, pe in enumerate(seg_state["pending"][:-1], 1):
                                    with open(pe["skill_path"]) as f: sk_txt = f.read()
                                    cands_k3[f"C{idx}"] = _seg_k3(adapter, seg_env, sk_txt, os.path.join(seg_dir, f"attr_c{idx}")); skills_map[f"C{idx}"] = sk_txt; scores_map[f"C{idx}"] = pe["score"]; seg_state["attr_rollouts"] += 3 * _seg_n
                                best_name = max(cands_k3, key=lambda n: _seg_mean(cands_k3[n])); best_idx = 0 if best_name == "S0" else int(best_name[1:])
                                dec["attribution"] = {n: round(_seg_mean(v), 4) for n, v in cands_k3.items()}; dec["rollback_to"] = best_name'''
rep(old_attr, new_attr)
# racing 时 next_k3 = cands_k3[best_name] 可能是 None(C_i 没有 k3 口径)→ 回退用 S0 的新鲜 k3 作下一段的缓存起点(下一段会另测 fresh)
rep('''                            next_k3 = cands_k3[best_name]
                            print(f"    [seg-gate] 段 {seg_id} 段末:d_fresh={d_fresh:+.4f} → 失败;归因 {dec['attribution']} → 回滚到 {best_name}")''',
    '''                            next_k3 = cands_k3.get(best_name) or seg_state["start_k3_fresh"]
                            seg_mem_update = {"seg_id": seg_id, "pending": list(seg_state["pending"]), "best_idx": best_idx, "d_fresh": d_fresh, "race": race, "decision": "seg_rollback"}
                            print(f"    [seg-gate] 段 {seg_id} 段末:d_fresh={d_fresh:+.4f} → 失败;归因 {dec['attribution']} → 回滚到 {best_name}")''')
rep('''                            next_k3 = cand_k3
                            print(f"    [seg-gate] 段 {seg_id} 段末:cand k3={_seg_mean(cand_k3):.4f} vs 起点新鲜 {_seg_mean(seg_state['start_k3_fresh']):.4f} d_fresh={d_fresh:+.4f} → KEEP(缓存口径 d={d_cached:+.4f})")''',
    '''                            next_k3 = cand_k3
                            seg_mem_update = {"seg_id": seg_id, "pending": list(seg_state["pending"]), "best_idx": None, "d_fresh": d_fresh, "d_fresh_se": _v3_paired_se(cand_k3, seg_state["start_k3_fresh"]), "race": None, "decision": "seg_keep"}
                            print(f"    [seg-gate] 段 {seg_id} 段末:cand k3={_seg_mean(cand_k3):.4f} vs 起点新鲜 {_seg_mean(seg_state['start_k3_fresh']):.4f} d_fresh={d_fresh:+.4f} → KEEP(缓存口径 d={d_cached:+.4f})")''')
# 每步变量
rep('''                seg_rollback_edits = None   # seg-gate:回滚时整段的 edit
                seg_rollback_by = None''', '''                seg_rollback_edits = None   # seg-gate:回滚时整段的 edit
                seg_rollback_by = None
                seg_mem_update = None   # seg-gate v3:段末对账本的改标''')

# ── 4) buffer 条目:v3 加 ops(一行一条)+ seg_id;段末改标本段早先条目 ──
rep('''                step_buffer.append(buf_entry)

                # Persist step digest for step buffer context''', '''                # ── seg-gate v3:账本(每条 op 一行,harness 写判决)──
                if verifier_memory:
                    _ops_now = [short_item_summary(item, update_mode) for item in ranked_items if isinstance(item, dict)] if ranked_patch else []
                    _cand_rates = _v3_rates_from_results(sel_results); _ref_rates = _v3_rates_from_results(ref_results)
                    _se1 = _v3_paired_se(_cand_rates, _ref_rates if _ref_rates else None)
                    _d1 = round(float(cand_gate_score) - float(gate_ref_score), 4) if _ops_now else None
                    _lab = ("accepted" if action.startswith("accept") else "rejected" if "reject" in action else "blind-accepted" if action == "blind_accept"
                            else "accepted" if action == "seg_keep" else "rolled-back" if action in ("seg_rollback", "early_stop_rollback") else action)
                    buf_entry["seg_id"] = step_rec.get("seg_id")
                    buf_entry["ops"] = [dict(title=_v3_op_title(e), op=e.get("op") or e.get("type"), label=_lab, d=_d1, se=(round(_se1, 4) if _se1 is not None else None), k=1) for e in _ops_now]
                    if seg_mem_update:
                        _pend = seg_mem_update["pending"]; _bi = seg_mem_update["best_idx"]; _race = seg_mem_update.get("race") or {}; _per = _race.get("per", {})
                        for _pi, _pe in enumerate(_pend, 1):
                            _ent = buf_entry if _pe["step"] == global_step else next((e for e in step_buffer if e.get("step") == _pe["step"]), None)
                            if _ent is None: continue
                            if seg_mem_update["decision"] == "seg_keep": _nl, _d, _se, _k = "accepted", seg_mem_update["d_fresh"], seg_mem_update.get("d_fresh_se"), 3
                            elif _pi <= (_bi or 0): _nl, _d, _se, _k = "accepted", _per.get(f"C{_pi}", {}).get("d"), _per.get(f"C{_pi}", {}).get("se"), _per.get(f"C{_pi}", {}).get("k")
                            elif _pi == (_bi or 0) + 1 and _per.get(f"C{_pi}") is not None: _r = _per[f"C{_pi}"]; _nl, _d, _se, _k = ("undecidable" if _r["undecidable"] else "attributed-harmful"), _r["d"], _r["se"], _r["k"]
                            else: _nl, _d, _se, _k = "rolled-back", (seg_mem_update["d_fresh"] if _pi == len(_pend) else None), None, (3 if _pi == len(_pend) else None)
                            for _o in _ent.get("ops", []): _o["label"] = _nl; _o["d"] = (round(float(_d), 4) if _d is not None else _o.get("d")); _o["se"] = (round(float(_se), 4) if _se is not None else _o.get("se")); _o["k"] = _k or _o.get("k")
                            if _ent is not buf_entry:
                                _dp2 = os.path.join(out_root, "steps", f"step_{_pe['step']:04d}", "trajectory_digest.json")
                                try:
                                    with open(_dp2, "w") as f: json.dump(_ent, f, ensure_ascii=False, indent=1)
                                except Exception: pass
                    if verifier_memory and "rejected_edits" in buf_entry:
                        buf_entry["rejected_edits_count"] = len(buf_entry["rejected_edits"]); buf_entry.pop("rejected_edits", None)   # 原文不再进 prompt(账本一行一条)
                step_buffer.append(buf_entry)

                # Persist step digest for step buffer context''')
open(T, "w").write(s)
c = open(C).read(); old = '    "evaluation.ref_retest": "ref_retest",'
assert c.count(old) == 1; c = c.replace(old, old + '\n    "evaluation.verifier_memory": "verifier_memory",\n    "evaluation.verifier_memory_segments": "verifier_memory_segments",\n    "evaluation.attr_race": "attr_race",\n    "evaluation.attr_k_start": "attr_k_start",\n    "evaluation.attr_k_max": "attr_k_max",'); open(C, "w").write(c)
import ast; ast.parse(s); ast.parse(c); print("seg-gate v3 补丁已打进 runs/x17/repo_v3;语法通过")
