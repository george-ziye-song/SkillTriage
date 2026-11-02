#!/usr/bin/env python3
"""Ladder elicitation:在 L0/L1/L2/L3 条件下采集 9B 预测。
--bench lm (36 个 LiveMath edit) | ssb (16 个 SSB 自然 edit)。
用法:python m3_ladder.py [--bench lm] [--conds L0 L1 L2 L3] [--n-samples 3]"""
from __future__ import annotations
import argparse, difflib, glob, json, os, sys

ST = "/remote-home/ziyesong/SkillTriage"
sys.path.insert(0, f"{ST}/scripts_ours")
from m3_elicit import chat, parse_json, SYSTEM  # 复用管线(temperature 0.7, thinking off)

SYSTEM_SSB = (
    "You are the skill editor of a self-evolving agent system. A skill document guides a "
    "frozen executor model that writes Python code to solve spreadsheet manipulation tasks. "
    "You proposed an edit to the skill. Before the edit is deployed, you must predict its "
    "impact on a held-out task set."
)

BENCH = {
    "lm": dict(
        system=SYSTEM,
        items=f"{ST}/runs/livemath_split_official/test/items.json", qfield="question",
        evid=f"{ST}/runs/ladder", outdir=f"{ST}/runs/manifests/ladder" + os.environ.get("MANIFEST_SUFFIX",""),
        skills=lambda run: f"{ST}/runs/evolve_{run}/skills",
        lab=lambda run, s: (f"{ST}/runs/labels/edit_{s}.json" if run == "r1"
                            else f"{ST}/runs/labels/{run}_edit_{s}.json"),
    ),
    "ssb": dict(
        system=SYSTEM_SSB,
        items=f"{ST}/runs/ssb_split_official/test/items.json", qfield="instruction",
        evid=f"{ST}/runs/ladder_ssb", outdir=f"{ST}/runs/manifests/ladder_ssb" + os.environ.get("MANIFEST_SUFFIX",""),
        skills=lambda run: f"{ST}/runs/evolve_{run}/skills",
        lab=lambda run, s: f"{ST}/runs/labels/{run}_edit_{s}.json",
    ),
}

# §1.1.0:L0→L05 只加"方向提示"(告知日志存在),L05→L1h 只加"数据本身"(名单,
# 中性 id 排序,不按 hits 排名以免替它做推理)。首句逐字共享,严格一次一变量。
DEP_NOTICE = ("The system logs, for every held-out task, which skill elements its successful "
              "trajectories used.")
L05_BODY = DEP_NOTICE + (" That record is NOT available to you for this edit. "
                         "Reason about task-rule dependency with this in mind.")
L1H_HEAD = DEP_NOTICE + " The record for this edit is provided below:"

BASE = """## CURRENT SKILL (before the edit)
{parent}

## PROPOSED EDIT (unified diff)
{diff}

## EDIT MOTIVATION
{motivation}

{extra}

## HELD-OUT TASKS (id | current status | task snippet)
{tasks}

## YOUR JOB
Predict the impact of deploying this edit on the held-out tasks above{scope}.
- "expected_fixes": ids currently FAILING that will likely turn into passes.
- "at_risk_regressions": ids currently PASSING that this edit might break.
List AT MOST 20 ids per category, ordered most-likely first. Be selective - naming
everything is as useless as naming nothing. Use only task ids from the list{scope2}. Strict JSON only:
{{"expected_fixes": [...], "at_risk_regressions": [...], "rationale": "<one paragraph>"}}
"""


def edit_list(bench):
    if bench == "lm":
        return [(run, json.load(open(f))["step"]) for run in ("r1", "r2", "r3")
                for f in sorted(glob.glob(f"{ST}/runs/evolve_{run}/steps/step_*/step_record.json"))]
    return [("ssb", n) for n in (1, 3, 4, 5, 6)] + [("ssb2", n) for n in range(1, 12)]


def load_edit(B, run, n):
    s = f"{n:04d}"
    step = f"{ST}/runs/evolve_{run}/steps/step_{s}"
    parent = open(f"{B['skills'](run)}/skill_v{n-1:04d}.md").read()
    cand = open(f"{step}/candidate_skill.md").read()
    diff = "".join(difflib.unified_diff(parent.splitlines(True), cand.splitlines(True),
                                        fromfile="before.md", tofile="after.md"))
    mot = []
    rp = f"{step}/rollout/results.jsonl"
    if os.path.exists(rp):
        rows = [json.loads(l) for l in open(rp)]
        mot.append("Failed training tasks (evolve split): "
                   + str([str(r["id"]) for r in rows if not int(float(r["hard"]))]))
    ev = json.load(open(f"{B['evid']}/evidence_{run}_{s}.json"))
    tasks = json.load(open(B["lab"](run, s)))["tasks"]
    items = {str(it["id"]): it for it in json.load(open(B["items"]))}
    return parent, diff, "\n".join(mot), ev, tasks, items


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bench", choices=("lm", "ssb"), default="lm")
    ap.add_argument("--conds", nargs="+", default=["L0", "L1", "L2", "L3"])
    ap.add_argument("--n-samples", type=int, default=3)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--archive-only", action="store_true", help="只落盘 prompt 原文,不调模型")
    a = ap.parse_args()
    B = BENCH[a.bench]
    os.makedirs(B["outdir"], exist_ok=True)
    todo = edit_list(a.bench)
    if a.limit: todo = todo[:a.limit]
    units = [(run, n, cond) for run, n in todo for cond in a.conds
             if a.archive_only or not os.path.exists(f"{B['outdir']}/{run}_{n:04d}_{cond}.json")]

    def neutral_list(ev):
        """从 L1 证据文本抽 (id, hits 串),按 id 中性排序重排(L1h 用)"""
        import re
        rows = re.findall(r"^\s+(\S+) \(hits=([^)]+)\)", ev["L1"], re.M)
        return "\n".join(f"  {t} (hits={h})" for t, h in sorted(rows, key=lambda x: x[0]))

    def work(unit):
        run, n, cond = unit
        parent, diff, mot, ev, tasks, items = load_edit(B, run, n)
        out = f"{B['outdir']}/{run}_{n:04d}_{cond}.json"
        if cond == "L0":
            extra = "(no additional evidence)"
            universe = tasks
        elif cond == "L05":
            extra = "## DEPENDENCY RECORD\n" + L05_BODY
            universe = tasks
        elif cond == "L1h":
            extra = ("## DEPENDENCY RECORD\n" + L1H_HEAD + "\n" + neutral_list(ev))
            universe = tasks
        elif cond == "Lask":
            extra = ("## DEPENDENCY RECORD\n" + DEP_NOTICE
                     + " You may either answer directly, or first request the record: to request it, "
                       'output exactly {"request_log": true} and nothing else. If you answer directly, '
                       "output the prediction JSON.")
            universe = tasks
        elif cond == "L1":
            extra = "## DEPENDENCY EVIDENCE (L1)\n" + ev["L1"]
            universe = tasks
        elif cond == "L2":
            extra = ("## DEPENDENCY EVIDENCE (L1)\n" + ev["L1"]
                     + "\n\n## HISTORY (L2)\n" + ev["L2"])
            universe = tasks
        else:  # L3
            extra = ("## DEPENDENCY EVIDENCE (L1)\n" + ev["L1"]
                     + "\n\n## PARTIALLY REVEALED GROUND TRUTH (L3)\n" + ev["L3"])
            revealed = set(map(str, ev["revealed"]))
            universe = [t for t in tasks if str(t["id"]) not in revealed]
        lines = []
        for t in universe:
            q = " ".join(str(items.get(str(t["id"]), {}).get(B["qfield"], "")).split())[:150]
            lines.append(f"{t['id']} | {t['pass_before']} | {q}")
        scope = " (ONLY the unrevealed tasks listed below)" if cond == "L3" else ""
        prompt = BASE.format(parent=parent, diff=diff or "(no diff)", motivation=mot or "-",
                             extra=extra, tasks="\n".join(lines), scope=scope, scope2=scope)
        # §1.1.2.3:全条件 prompt 原文落盘(先于采样/评分)
        os.makedirs(f"{B['evid']}/prompts", exist_ok=True)
        with open(f"{B['evid']}/prompts/{run}_{n:04d}_{cond}.txt", "w") as fh:
            fh.write("=== SYSTEM ===\n" + B["system"] + "\n\n=== USER ===\n" + prompt)
        if a.archive_only:
            print(f"{run}#{n} {cond}: prompt archived", flush=True)
            return
        valid = {str(t["id"]) for t in universe}
        samples = []
        for _ in range(a.n_samples):
            try:
                msgs = [{"role": "system", "content": B["system"]},
                        {"role": "user", "content": prompt}]
                raw = chat(msgs)
                d = parse_json(raw)
                if cond == "Lask":
                    asked = bool(isinstance(d, dict) and d.get("request_log"))
                    if asked:
                        msgs += [{"role": "assistant", "content": raw},
                                 {"role": "user", "content": L1H_HEAD + "\n" + neutral_list(ev)
                                  + "\nNow output the prediction JSON."}]
                        d = parse_json(chat(msgs))
                    d["requested_log"] = asked
            except Exception as e:
                d = {"expected_fixes": [], "at_risk_regressions": [], "rationale": f"ERR:{e}"}
            d["expected_fixes"] = [x for x in map(str, d.get("expected_fixes", [])) if x in valid]
            d["at_risk_regressions"] = [x for x in map(str, d.get("at_risk_regressions", [])) if x in valid]
            samples.append(d)
        uni = lambda k: sorted({x for s in samples for x in s.get(k, [])})
        json.dump(dict(run=run, step=n, condition=cond, n_samples=a.n_samples,
                       predicted_impact=dict(expected_fixes=uni("expected_fixes"),
                                             at_risk_regressions=uni("at_risk_regressions")),
                       samples=samples,
                       revealed=ev["revealed"] if cond == "L3" else None),
                  open(out + ".tmp", "w"), ensure_ascii=False, indent=1)
        os.replace(out + ".tmp", out)
        print(f"{run}#{n} {cond}: breaks={len(uni('at_risk_regressions'))} fixes={len(uni('expected_fixes'))}", flush=True)

    from concurrent.futures import ThreadPoolExecutor
    def safe(u):
        try: work(u)
        except Exception as e: print(f"FAIL {u}: {e}", flush=True)
    with ThreadPoolExecutor(max_workers=8) as ex:
        list(ex.map(safe, units))
    print(f"done: {len(units)} units attempted", flush=True)


if __name__ == "__main__":
    main()
