#!/usr/bin/env python3
"""phase11 §三 验收报告(directives 硬要求:timeout 率 <5% 先报再分析)。

四项:
  1 infra 失败率(精确标记,沿用 phase5_infra_audit 口径;**不可用 "500" 等宽松串**,会撞单元格数值)
  2 slow_update 的 no_content 次数(历史:43 次触发、41 次静默失败)
  3 analyst_crash.jsonl 行数(本轮新加的留痕,用来把 skip_no_patches 拆成两类)
  4 12 步的 accept/reject 与 gate 分数
"""
from __future__ import annotations
import glob, json, os, sys

ST = "/remote-home/ziyesong/SkillTriage"
INFRA = ("task-timeout", "llm-call-failed", "Connection reset", "Broken pipe", "chat call failed")


def audit(out_root, arm, crash_log):
    if not os.path.isdir(out_root):
        return None
    r = {"arm": arm, "out_root": out_root}
    # ---- 1 进化 rollout 的 infra 率 ----
    tot = bad = 0; per_reason = {}
    for f in glob.glob(f"{out_root}/steps/step_*/**/results.jsonl", recursive=True):
        for l in open(f):
            try: rec = json.loads(l)
            except Exception: continue
            tot += 1
            fr = str(rec.get("fail_reason", ""))
            for m in INFRA:
                if m in fr:
                    bad += 1; per_reason[m] = per_reason.get(m, 0) + 1; break
    r["rollout_total"] = tot
    r["rollout_infra"] = bad
    r["rollout_infra_rate"] = round(100 * bad / tot, 2) if tot else None
    r["infra_by_reason"] = per_reason
    r["acceptance_infra_lt5"] = (r["rollout_infra_rate"] is not None and r["rollout_infra_rate"] < 5)

    # ---- 2 slow update ----
    slow = glob.glob(f"{out_root}/slow_update/epoch_*/slow_result.json")
    acts = {}
    for f in slow:
        try: a = json.load(open(f)).get("action", "?")
        except Exception: a = "unreadable"
        acts[a] = acts.get(a, 0) + 1
    r["slow_update_files"] = len(slow)
    r["slow_update_actions"] = acts
    r["slow_update_no_content"] = acts.get("no_content", 0)

    # ---- 3 analyst 崩溃留痕 ----
    n = 0; kinds = {}
    if os.path.exists(crash_log):
        for l in open(crash_log):
            try: d = json.loads(l)
            except Exception: continue
            n += 1; kinds[d.get("kind", "?")] = kinds.get(d.get("kind", "?"), 0) + 1
    r["analyst_crash_lines"] = n
    r["analyst_crash_kinds"] = kinds

    # ---- 4 12 步 ----
    steps = []
    for f in sorted(glob.glob(f"{out_root}/steps/step_*/step_record.json")):
        d = json.load(open(f))
        steps.append(dict(step=d.get("step"), action=d.get("action"),
                          rollout_hard=d.get("rollout_hard"),
                          n_patches=d.get("n_patches"),
                          gate=d.get("candidate_gate_score"), best=d.get("best_score"),
                          skill_len=d.get("skill_len"),
                          rollout_s=(d.get("timing") or {}).get("rollout_s")))
    r["steps"] = steps
    r["n_steps"] = len(steps)
    r["n_accept"] = sum(1 for s in steps if str(s["action"]).startswith("accept"))
    r["n_reject"] = sum(1 for s in steps if str(s["action"]).startswith("reject"))
    r["n_skip_no_patches"] = sum(1 for s in steps if s["action"] == "skip_no_patches")
    return r


def main():
    os.makedirs(f"{ST}/runs/analysis/phase11", exist_ok=True)
    out = {}
    for arm, root in (("a9", f"{ST}/runs/evolve_x3a"), ("b35", f"{ST}/runs/evolve_x3b")):
        r = audit(root, arm, f"{ST}/runs/x3/analyst_crash_{arm}.jsonl")
        if r is None:
            print(f"[{arm}] 尚无输出"); continue
        out[arm] = r
        print(f"\n=== 臂 {arm} 验收")
        print(f"  ① 进化 rollout infra 失败率 = {r['rollout_infra_rate']}% "
              f"({r['rollout_infra']}/{r['rollout_total']})  验收线 <5% → "
              f"{'通过' if r['acceptance_infra_lt5'] else '**不通过**'}")
        if r["infra_by_reason"]: print(f"     分项 {r['infra_by_reason']}")
        print(f"  ② slow_update:{r['slow_update_files']} 次,动作分布 {r['slow_update_actions']} "
              f"(no_content {r['slow_update_no_content']})")
        print(f"  ③ analyst 崩溃留痕 {r['analyst_crash_lines']} 行 {r['analyst_crash_kinds']}")
        print(f"  ④ {r['n_steps']} 步:accept {r['n_accept']} / reject {r['n_reject']} / "
              f"skip_no_patches {r['n_skip_no_patches']}")
        for s in r["steps"]:
            print(f"     step{s['step']:>3}: {str(s['action'])[:18]:18s} rollout_hard={s['rollout_hard']} "
                  f"gate={s['gate']} best={s['best']} patches={s['n_patches']} "
                  f"rollout_s={s['rollout_s']}")
    json.dump(out, open(f"{ST}/runs/analysis/phase11/section3_acceptance.json", "w"),
              ensure_ascii=False, indent=1)
    print(f"\nsaved runs/analysis/phase11/section3_acceptance.json")


if __name__ == "__main__":
    main()
