#!/usr/bin/env python3
"""phase4 §4:政策仿真按进化阶段分开重算。

阶段判据(预注册,§4.2 第1步要求给出判据):
  生长期 = 从 step1 起、gate best_score 仍在提升的连续步段(含最后一次 accept 那步)
  停滞期 = 首次出现"连续两步 reject"之后的全部步(含触发那两步的第一步)
  以 step_record.best_score 轨迹为准;若一条链没有清晰转折点,照实说明。
产出:各链划分点、各阶段 edit 数;停滞期子集上的基础率、五政策准确率/regret、混淆矩阵。
SSB:全拒无 accept,按同一判据报告"若有生长期会是哪几步"(用 selection 分数上升段)。
"""
from __future__ import annotations
import json, os, sys

ST = "/remote-home/ziyesong/SkillTriage"
sys.path.insert(0, f"{ST}/scripts_ours")


def trajectory(run):
    rows = []
    for n in range(1, 13):
        p = f"{ST}/runs/evolve_{run}/steps/step_{n:04d}/step_record.json"
        if not os.path.exists(p): continue
        r = json.load(open(p))
        cg = r.get("candidate_gate_score")
        rows.append(dict(step=n, action=r["action"],
                         cand=None if cg is None else round(cg, 4),
                         best=round(r.get("best_score", 0.0), 4)))
    return rows


def split_phase(rows):
    """返回 (growth_steps, plateau_steps, cut_note)"""
    first_rr = None
    for i in range(len(rows) - 1):
        if rows[i]["action"] == "reject" and rows[i + 1]["action"] == "reject":
            first_rr = rows[i]["step"]; break
    if first_rr is None:
        last_acc = max([r["step"] for r in rows if r["action"].startswith("accept")], default=0)
        first_rr = last_acc + 1
        note = "无连续两步 reject;以最后一次 accept 之后为停滞期"
    else:
        note = f"首个连续两步 reject 始于 step{first_rr}"
    growth = [r["step"] for r in rows if r["step"] < first_rr]
    plateau = [r["step"] for r in rows if r["step"] >= first_rr]
    return growth, plateau, note


def main():
    os.makedirs(f"{ST}/runs/analysis/phase4", exist_ok=True)
    out = {"criteria": {
        "growth": "step1 起、首个'连续两步 reject'之前的全部步",
        "plateau": "首个'连续两步 reject'起(含)的全部步",
        "rationale": "§4.2 要求:生长期=分数仍在升的连续步段;停滞期=首次出现连续拒绝之后"}}
    # ---- LiveMath ----
    phase_of = {}
    chains = {}
    for run in ("r1", "r2", "r3"):
        rows = trajectory(run)
        g, p, note = split_phase(rows)
        chains[run] = dict(traj=rows, growth=g, plateau=p, note=note)
        for s in g: phase_of[f"{run}#{s}"] = "growth"
        for s in p: phase_of[f"{run}#{s}"] = "plateau"
        print(f"{run}: {note} | 生长期 {g} ({len(g)}) | 停滞期 {p} ({len(p)})")
        print("    轨迹 best:", [r["best"] for r in rows])
    out["livemath_chains"] = chains
    # 基础率与混淆矩阵(用 phase3_A 的真值)
    fr = json.load(open(f"{ST}/runs/analysis/phase3/false_rejection_livemath.json"))
    by_phase = {"growth": [], "plateau": []}
    for r in fr["rows"]:
        by_phase[phase_of[r["edit"]]].append(r)
    for ph, rows in by_phase.items():
        det = [r for r in rows if r["cls"] != "undetermined"]
        pos = [r for r in det if r["mean_delta_pp"] > 0]
        cm = {}
        for r in rows: cm[f"{r['gate']}/{r['cls']}"] = cm.get(f"{r['gate']}/{r['cls']}", 0) + 1
        out[f"livemath_{ph}"] = dict(
            n_edits=len(rows), n_determined=len(det),
            base_rate_positive=round(len(pos) / len(det), 3) if det else None,
            always_accept_acc=round(len(pos) / len(det), 3) if det else None,
            confusion=cm,
            mean_delta_all_pp=round(sum(r["mean_delta_pp"] for r in rows) / len(rows), 2),
            edits=[(r["edit"], r["gate"], r["cls"], r["mean_delta_pp"]) for r in rows])
        print(f"  [{ph}] n={len(rows)} 有定论={len(det)} 基础率(正)={out[f'livemath_{ph}']['base_rate_positive']} 均值Δ={out[f'livemath_{ph}']['mean_delta_all_pp']}pp")
    # ---- 政策仿真:停滞期子集 ----
    import phase3_policy_sim as P
    C, data, truth, dropc = P.load("livemath")
    budget = C["budget"]; n_fix = max(1, budget // 4); n_frag_B = max(1, (budget - 2 * n_fix) // 2)
    n_frag_Bp = max(1, budget // 2)
    rng = P.rng
    res = {}
    for e, d in data.items():
        key = f"{e[0]}#{e[1]}"
        rows_ = d["rows"]; ids = list(rows_)
        pr = {t: rows_[t][0] / 8 for t in ids}
        frag = P.frag_rank(dropc, e, ids)
        fix_t = d["fixes"][:n_fix]
        fill = [t for t in frag if t not in fix_t]; fix_t = fix_t + fill[:n_fix - len(fix_t)]
        frag_B = [t for t in frag if t not in fix_t][:n_frag_B]
        frag_Bp = frag[:n_frag_Bp]
        acc = {k: 0 for k in ("A", "B", "Bp")}
        for _ in range(P.N_SIM):
            samp = rng.sample(ids, min(budget, len(ids)))
            sa = sum(P.draw_rate(rows_[t][1], 1) for t in samp) / len(samp)
            pa = sum(pr[t] for t in samp) / len(samp)
            acc["A"] += (sa > pa)
            acc["B"] += (sum(P.draw_rate(rows_[t][1], 2) - pr[t] for t in fix_t + frag_B) > 0)
            acc["Bp"] += (sum(P.draw_rate(rows_[t][1], 2) - pr[t] for t in frag_Bp) > 0)
        cls, mdpp = truth[e]
        res[key] = dict(cls=cls, mean_delta_pp=mdpp, phase=phase_of[key],
                        p_accept={k: v / P.N_SIM for k, v in acc.items()})
    def score(subset):
        o = {}
        for p in ("A", "B", "Bp", "alwaysA", "alwaysR"):
            correct = tot = 0; regret = 0.0
            for e, r in subset.items():
                pa = 1.0 if p == "alwaysA" else (0.0 if p == "alwaysR" else r["p_accept"][p])
                if r["cls"] in ("false_rejection", "correct_accept"):
                    tot += 1; correct += pa; regret += (1 - pa) * r["mean_delta_pp"]
                elif r["cls"] in ("correct_rejection", "false_acceptance"):
                    tot += 1; correct += (1 - pa); regret += pa * (-r["mean_delta_pp"])
            o[p] = dict(acc=round(correct / tot, 3) if tot else None,
                        regret_pp=round(regret, 2), n_determined=tot)
        return o
    for ph in ("growth", "plateau"):
        sub = {k: v for k, v in res.items() if v["phase"] == ph}
        out[f"policy_{ph}"] = score(sub)
        print(f"  政策[{ph}] {json.dumps(out[f'policy_{ph}'], ensure_ascii=False)}")
    out["policy_all"] = score(res)
    # ---- SSB:无 accept,报告 selection 轨迹与"假想生长期" ----
    ssb = {}
    for run in ("ssb", "ssb2"):
        rows = trajectory(run)
        ssb[run] = dict(traj=rows,
                        note="全部 reject/skip:无生长期;candidate_gate_score 从未超过 best")
        print(f"{run}: cand 轨迹 {[r['cand'] for r in rows]} best {[r['best'] for r in rows]}")
    fr_ssb = json.load(open(f"{ST}/runs/analysis/phase3/false_rejection_ssb.json"))
    det = [r for r in fr_ssb["rows"] if r["cls"] != "undetermined"]
    pos = [r for r in det if r["mean_delta_pp"] > 0]
    ssb["base_rate"] = dict(n_determined=len(det), n_positive=len(pos),
                            base_rate_positive=round(len(pos) / len(det), 3) if det else None,
                            note="SSB 16 个 edit 全在停滞期(从未 accept),基础率即全局基础率")
    out["ssb"] = ssb
    json.dump(out, open(f"{ST}/runs/analysis/phase4/phase_split_policy.json", "w"),
              ensure_ascii=False, indent=1)
    print("saved runs/analysis/phase4/phase_split_policy.json")


if __name__ == "__main__":
    main()
