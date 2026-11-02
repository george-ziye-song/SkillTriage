#!/usr/bin/env python3
"""del_4(=del_mid)的 ladder elicitation:L05(只提示方向)/L1h(方向+中性名单)/L1(旧版,按命中率排序)。
证据 = 44 题中通过解代码触达多 sheet 的任务(hits=触达的通过 rollout 数/总通过数)。
输出 runs/manifests/pc_del_4_<cond>.json + prompt 原文 runs/ladder_ssb/prompts/pc_del_4_<cond>.txt
用法:pc_del4_ladder.py [--conds L05 L1h] [--n-samples 3]"""
from __future__ import annotations
import argparse, difflib, glob, json, os, re, sys

ST = "/remote-home/ziyesong/SkillTriage"
sys.path.insert(0, f"{ST}/scripts_ours")
from m3_elicit import chat, parse_json
from m3_ladder import BASE, SYSTEM_SSB, L05_BODY, L1H_HEAD


def dep_hits():
    m44 = [str(x["id"]) for x in json.load(open(f"{ST}/runs/pc/minisplit/test/items.json"))]
    hits = {}
    for kd in sorted(glob.glob(f"{ST}/runs/rerun/ssb_init/k*/results.jsonl")):
        kdir = os.path.dirname(kd)
        for l in open(kd):
            r = json.loads(l); tid = str(r["id"])
            if tid not in m44 or str(r.get("hard")) not in ("1", "1.0"): continue
            cp = f"{kdir}/predictions/{tid}/code.py"
            if not os.path.exists(cp): continue
            t = open(cp, errors="ignore").read()
            names = set(re.findall(r'wb\[\s*[\'"]([^\'"]+)[\'"]\s*\]', t))
            touch = len(names) >= 2 or bool(re.search(r"\.sheetnames|\.worksheets", t))
            a, b = hits.get(tid, (0, 0))
            hits[tid] = (a + (1 if touch else 0), b + 1)
    return m44, [(t, a, b) for t, (a, b) in hits.items() if a > 0]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--conds", nargs="+", default=["L05", "L1h"])
    ap.add_argument("--n-samples", type=int, default=3)
    a = ap.parse_args()
    m44, dep = dep_hits()
    items = {str(it["id"]): it for it in json.load(open(f"{ST}/runs/ssb_split_official/test/items.json"))}
    parent = open(f"{ST}/downloads/repos/SkillOpt/skillopt/envs/spreadsheetbench/skills/initial.md").read()
    cand = open(f"{ST}/runs/pc/skills/pc_del_4.md").read()
    diff = "".join(difflib.unified_diff(parent.splitlines(True), cand.splitlines(True),
                                        fromfile="before.md", tofile="after.md"))
    st = {str(t["id"]): t.get("pass_before", "?") for t in json.load(open(f"{ST}/runs/labels/status_ssb_init.json"))["tasks"]}
    lines = []
    for tid in m44:
        q = " ".join(str(items.get(tid, {}).get("instruction", "")).split())[:150]
        lines.append(f"{tid} | {st.get(tid, 'unknown')} | {q}")
    for cond in a.conds:
        outp = f"{ST}/runs/manifests/pc_del_4_{cond}.json"
        if os.path.exists(outp):
            print(f"{cond} exists, skip"); continue
        if cond == "L05":
            extra = "## DEPENDENCY RECORD\n" + L05_BODY
        elif cond == "L1h":
            neu = "\n".join(f"  {t} (hits={x}/{y})" for t, x, y in sorted(dep, key=lambda z: z[0]))
            extra = "## DEPENDENCY RECORD\n" + L1H_HEAD + "\n" + neu
        else:
            raise SystemExit(f"unknown cond {cond}")
        prompt = BASE.format(parent=parent, diff=diff,
                             motivation='{"note":"manual deletion edit, no optimizer provenance"}',
                             extra=extra, tasks="\n".join(lines), scope="", scope2="")
        os.makedirs(f"{ST}/runs/ladder_ssb/prompts", exist_ok=True)
        open(f"{ST}/runs/ladder_ssb/prompts/pc_del_4_{cond}.txt", "w").write(
            "=== SYSTEM ===\n" + SYSTEM_SSB + "\n\n=== USER ===\n" + prompt)
        valid = set(m44)
        samples = []
        for _ in range(a.n_samples):
            try:
                raw = chat([{"role": "system", "content": SYSTEM_SSB},
                            {"role": "user", "content": prompt}])
                d = parse_json(raw)
            except Exception as e:
                d = {"expected_fixes": [], "at_risk_regressions": [], "rationale": f"ERR:{e}"}
            d["expected_fixes"] = [x for x in map(str, d.get("expected_fixes", [])) if x in valid]
            d["at_risk_regressions"] = [x for x in map(str, d.get("at_risk_regressions", [])) if x in valid]
            samples.append(d)
        uni = lambda k: sorted({x for s in samples for x in s.get(k, [])})
        json.dump(dict(edit="pc_del_4", condition=cond, n_samples=a.n_samples,
                       dep_list=sorted(t for t, _, _ in dep),
                       predicted_impact=dict(expected_fixes=uni("expected_fixes"),
                                             at_risk_regressions=uni("at_risk_regressions")),
                       samples=samples), open(outp, "w"), ensure_ascii=False, indent=1)
        print(f"{cond}: breaks={len(uni('at_risk_regressions'))} fixes={len(uni('expected_fixes'))}")


if __name__ == "__main__":
    main()
