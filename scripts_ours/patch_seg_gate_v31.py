#!/usr/bin/env python3
"""seg-gate v3.1(E3):逐步 gate 两侧各新鲜 k 次。配置 evaluation.gate_k(默认 1;>1 时强制参照重测,与候选同 k)。打在 runs/x17/repo_v3(已有 v3)。"""
import sys, shutil
R = "/remote-home/ziyesong/SkillTriage/runs/x17/repo_v3/skillopt"; T = f"{R}/engine/trainer.py"; C = f"{R}/config.py"
s = open(T).read()
if "seg-gate v3.1" in s: print("已打过 v3.1"); sys.exit(0)
assert "seg-gate v3" in s
shutil.copy2(T, T + ".v3"); shutil.copy2(C, C + ".v3")
def rep(old, new, count=1):
    global s; assert s.count(old) == count, f"锚点命中 {s.count(old)} 次(期望 {count}):\n{old[:120]}"; s = s.replace(old, new)
rep('''                step_rec["selection_hard"] = cand_hard
                step_rec["selection_soft"] = cand_soft

                # ── SkillTriage 参照重测(Phase 16)''', '''                step_rec["selection_hard"] = cand_hard
                step_rec["selection_soft"] = cand_soft
                # ── seg-gate v3.1(E3):逐步 gate 两侧各新鲜 k 次(gate_k>1 且非段式)。候选加采 k−1 次,与第 1 次合并成逐题均值 ──
                gate_k = int(cfg.get("gate_k", 1) or 1) if seg_m <= 0 else 1
                _v3_cand_rates_k = None; _v3_ref_rates_k = None
                if gate_k > 1:
                    _gk_env, _gk_n = _build_eval_env(split="valid_seen", env_num=cfg["sel_env_num"], seed=seed)
                    _acc = {t: [h] for t, h in _v3_rates_from_results(sel_results).items()} if sel_results else {}
                    _extra = _seg_k3(adapter, _gk_env, candidate_skill, os.path.join(step_dir, "selection_eval_k"), k=gate_k - 1)
                    for t, m in _extra.items(): _acc.setdefault(t, []).extend([m] * (gate_k - 1))
                    _v3_cand_rates_k = {t: sum(v) / len(v) for t, v in _acc.items()}
                    step_rec["selection_hard_k1"] = cand_hard; cand_hard = float(sum(_v3_cand_rates_k.values()) / max(len(_v3_cand_rates_k), 1))
                    step_rec["selection_hard"] = cand_hard; step_rec["gate_k"] = gate_k; step_rec["gate_rollouts"] = 2 * gate_k * _gk_n
                    sel_cache[cand_hash] = (cand_hard, cand_soft)
                    print(f"    [gate-k] 候选 {_gk_n}×{gate_k} 均值 {cand_hard:.4f}(第 1 次 {step_rec['selection_hard_k1']:.4f})")

                # ── SkillTriage 参照重测(Phase 16)''')
rep('''                ref_retest = int(cfg.get("ref_retest", 0) or 0)
                ref_fresh_hard = None; ref_results = None''', '''                ref_retest = 1 if gate_k > 1 else int(cfg.get("ref_retest", 0) or 0)   # v3.1:gate_k>1 强制参照新鲜同 k
                ref_fresh_hard = None; ref_results = None''')
rep('''                    ref_fresh_hard, _ref_soft = compute_score(ref_results)
                    step_rec["ref_cached_score"] = current_score''', '''                    ref_fresh_hard, _ref_soft = compute_score(ref_results)
                    if gate_k > 1:   # v3.1:参照也加采 k−1 次
                        _racc = {t: [h] for t, h in _v3_rates_from_results(ref_results).items()}
                        _rextra = _seg_k3(adapter, ref_env, current_skill, os.path.join(step_dir, "ref_retest_k"), k=gate_k - 1)
                        for t, m in _rextra.items(): _racc.setdefault(t, []).extend([m] * (gate_k - 1))
                        _v3_ref_rates_k = {t: sum(v) / len(v) for t, v in _racc.items()}; step_rec["ref_fresh_hard_k1"] = ref_fresh_hard
                        ref_fresh_hard = float(sum(_v3_ref_rates_k.values()) / max(len(_v3_ref_rates_k), 1))
                        print(f"    [gate-k] 参照 {ref_n}×{gate_k} 均值 {ref_fresh_hard:.4f}(第 1 次 {step_rec['ref_fresh_hard_k1']:.4f})")
                    step_rec["ref_cached_score"] = current_score''')
rep('''                    _cand_rates = _v3_rates_from_results(sel_results); _ref_rates = _v3_rates_from_results(ref_results)''',
    '''                    _cand_rates = _v3_cand_rates_k or _v3_rates_from_results(sel_results); _ref_rates = _v3_ref_rates_k or _v3_rates_from_results(ref_results)''')
rep('''se=(round(_se1, 4) if _se1 is not None else None), k=1) for e in _ops_now]''', '''se=(round(_se1, 4) if _se1 is not None else None), k=gate_k) for e in _ops_now]''')
open(T, "w").write(s)
c = open(C).read(); old = '    "evaluation.attr_k_max": "attr_k_max",'
assert c.count(old) == 1; c = c.replace(old, old + '\n    "evaluation.gate_k": "gate_k",'); open(C, "w").write(c)
import ast; ast.parse(s); ast.parse(c); print("seg-gate v3.1 补丁已打进 repo_v3;语法通过")
