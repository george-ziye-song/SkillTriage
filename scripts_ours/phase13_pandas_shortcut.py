#!/usr/bin/env python3
"""phase13 §一 (b)(c):两臂 held-out rollout 的 pandas 使用/报错率 + 反事实(装了 pandas 后重跑最终 code.py)。零 GPU。"""
import glob, json, os, re, shutil, subprocess, sys, tempfile, textwrap, collections
from concurrent.futures import ProcessPoolExecutor
import numpy as np
sys.path.insert(0, "/remote-home/ziyesong/SkillTriage/scripts_ours"); import phase9_layers as P
sys.path.insert(0, "/remote-home/ziyesong/SkillTriage/downloads/repos/SkillOpt")
from skillopt.envs.spreadsheetbench.evaluator import compare_workbooks
from skillopt.envs.spreadsheetbench.executor import RUNNER_TEMPLATE, _strip_path_assignments, generated_code_env
ST = P.ST; DS = f"{ST}/downloads/datasets/SpreadsheetBench/spreadsheetbench_verified_400"
PY = f"{ST}/venv/bin/python"          # 现在装了 pandas 3.0.6
TAGS = ["x3_init", "x3_init_d24", "x3a_s1", "x3a_s2", "x3a_s4", "x3b_s1", "x3b_s5"]
META = {str(r["id"]): r for r in json.load(open(f"{DS}/dataset.json"))}
PD = re.compile(r"^\s*(import\s+pandas|from\s+pandas)", re.M); OP = re.compile(r"^\s*(import\s+openpyxl|from\s+openpyxl)", re.M)
DU = re.compile(r"^\s*(import\s+dateutil|from\s+dateutil)", re.M)
def first_code(conv):
    for m in conv:
        if m.get("role") == "assistant":
            b = re.search(r"```(?:python)?\s*\n(.*?)```", str(m.get("content", "")), re.S)
            return b.group(1) if b else str(m.get("content", ""))
    return ""
def scan(tag):
    rows = []
    for f in sorted(glob.glob(f"{ST}/runs/rerun/{tag}/k*/results.jsonl")):
        k = f.split("/")[-2]
        for l in open(f):
            r = json.loads(l); t = str(r["id"])
            if t in P.DIRTY or any(m in str(r.get("fail_reason", "")) for m in P.INFRA): continue
            pdir = f"{ST}/runs/rerun/{tag}/{k}/predictions/{t}"
            conv = json.load(open(f"{pdir}/conversation.json")) if os.path.exists(f"{pdir}/conversation.json") else []
            c1 = first_code(conv); fin = open(f"{pdir}/code.py", errors="ignore").read() if os.path.exists(f"{pdir}/code.py") else ""
            rows.append(dict(tag=tag, k=k, id=t, hard=str(r.get("hard", "0")).strip() in ("1", "1.0", "True"),
                             t1_pandas=bool(PD.search(c1)), t1_openpyxl=bool(OP.search(c1)),
                             err_pandas=any("No module named 'pandas'" in str(m.get("content", "")) for m in conv if m.get("role") != "assistant"),
                             fin_pandas=bool(PD.search(fin) or DU.search(fin)), fin_openpyxl=bool(OP.search(fin)), n_turns=int(r.get("n_turns", 0) or 0)))
    return rows
def rerun(job):
    tag, k, tid = job
    try:
        m = META[tid]; ap = m["answer_position"]; sh = m.get("answer_sheet", ""); ape = f"{sh}!{ap}" if (ap and sh and "!" not in ap) else ap
        inits = sorted(glob.glob(f"{DS}/spreadsheet/{tid}/*_init.xlsx"))
        src = inits[0] if inits else f"{DS}/spreadsheet/{tid}/initial.xlsx"; gold = src.replace("_init.xlsx", "_golden.xlsx") if inits else f"{DS}/spreadsheet/{tid}/golden.xlsx"
        code = open(f"{ST}/runs/rerun/{tag}/{k}/predictions/{tid}/code.py", errors="ignore").read()
        with tempfile.TemporaryDirectory(prefix="p13cf_") as td:
            inp = os.path.join(td, os.path.basename(src)); shutil.copy2(src, inp); out = os.path.join(td, "1_pred.xlsx")
            runner = os.path.join(td, "runner.py"); open(runner, "w").write(RUNNER_TEMPLATE.format(input_path=inp, output_path=out, user_code_indented=textwrap.indent(_strip_path_assignments(code), "    ")))
            try: p = subprocess.run([PY, runner], cwd=td, env=generated_code_env(td, td), capture_output=True, text=True, timeout=120)
            except subprocess.TimeoutExpired: return (tag, k, tid, False, "timeout")
            if p.returncode != 0 or not os.path.exists(out): return (tag, k, tid, False, "exec/no-output")
            ok, msg = compare_workbooks(gold, out, ape); return (tag, k, tid, bool(ok), "" if ok else "mismatch")
    except Exception as e: return (tag, k, tid, False, f"unexpected {type(e).__name__}")
def main():
    allrows = {t: scan(t) for t in TAGS}
    print(f"{'tag':12s} {'行':>5s} {'通过':>6s} {'T1用pandas':>9s} {'T1用openpyxl':>10s} {'遇pandas错':>9s} {'终稿pandas':>9s} {'终稿openpyxl':>10s} {'遇错题通过':>9s} {'未遇错题通过':>10s} {'轮数中位':>6s}")
    stats = {}
    for t, rows in allrows.items():
        n = len(rows); f = lambda key: 100 * np.mean([r[key] for r in rows]) if rows else float("nan")
        hit = [r for r in rows if r["err_pandas"]]; nohit = [r for r in rows if not r["err_pandas"]]
        s = dict(n=n, pass_pct=round(f("hard"), 2), t1_pandas_pct=round(f("t1_pandas"), 2), t1_openpyxl_pct=round(f("t1_openpyxl"), 2), err_pandas_pct=round(f("err_pandas"), 2),
                 fin_pandas_pct=round(f("fin_pandas"), 2), fin_openpyxl_pct=round(f("fin_openpyxl"), 2),
                 pass_if_hit=round(100 * np.mean([r["hard"] for r in hit]), 2) if hit else None, pass_if_nohit=round(100 * np.mean([r["hard"] for r in nohit]), 2) if nohit else None,
                 n_turns_median=float(np.median([r["n_turns"] for r in rows])) if rows else None)
        stats[t] = s
        print(f"{t:12s} {n:5d} {s['pass_pct']:6.2f} {s['t1_pandas_pct']:9.1f} {s['t1_openpyxl_pct']:10.1f} {s['err_pandas_pct']:9.1f} {s['fin_pandas_pct']:9.1f} {s['fin_openpyxl_pct']:10.1f} {str(s['pass_if_hit']):>9s} {str(s['pass_if_nohit']):>10s} {s['n_turns_median']:6.0f}")
    # 双比例 z 检验:第 1 轮 pandas 率,B 终点 vs A 终点
    def ztest(a, b):
        pa, pb = np.mean([r["t1_pandas"] for r in a]), np.mean([r["t1_pandas"] for r in b]); pp = (pa * len(a) + pb * len(b)) / (len(a) + len(b))
        se = np.sqrt(pp * (1 - pp) * (1 / len(a) + 1 / len(b))); z = (pb - pa) / se if se else 0
        from math import erf, sqrt; return round(100 * (pb - pa), 2), round(2 * (1 - 0.5 * (1 + erf(abs(z) / sqrt(2)))), 6)
    d, p = ztest(allrows["x3a_s4"], allrows["x3b_s5"]); print(f"\n第 1 轮 pandas 率 B 终点 − A 终点 = {d:+.2f}pp(z 检验 p={p})")
    d2, p2 = ztest(allrows["x3_init_d24"], allrows["x3b_s5"]); print(f"第 1 轮 pandas 率 B 终点 − init_d24 = {d2:+.2f}pp(p={p2})")
    stats["ztest"] = dict(B_minus_A_t1_pandas_pp=d, p=p, B_minus_init_pp=d2, p_init=p2)
    # (c) 反事实
    jobs = [(r["tag"], r["k"], r["id"]) for rows in allrows.values() for r in rows if (not r["hard"]) and r["fin_pandas"]]
    print(f"\n反事实:hard=0 且终稿 import pandas/dateutil 的行 {len(jobs)} 条,用 venv(pandas 3.0.6)沙箱重跑", flush=True)
    res = {}
    with ProcessPoolExecutor(8) as ex:
        for tag, k, tid, ok, why in ex.map(rerun, jobs, chunksize=4): res[(tag, k, tid)] = ok
    print(f"{'tag':12s} {'重跑':>5s} {'转通过':>5s} {'原通过率':>8s} {'修正后':>8s} {'增量pp':>6s}")
    corr = {}
    for t, rows in allrows.items():
        per = collections.defaultdict(list)
        for r in rows: per[r["id"]].append(r["hard"] or res.get((t, r["k"], r["id"]), False))
        per0 = collections.defaultdict(list)
        for r in rows: per0[r["id"]].append(r["hard"])
        m0 = 100 * np.mean([np.mean(v) for v in per0.values()]); m1 = 100 * np.mean([np.mean(v) for v in per.values()])
        nj = sum(1 for j in jobs if j[0] == t); nk = sum(1 for j in jobs if j[0] == t and res.get(j))
        corr[t] = dict(rerun=nj, flipped=nk, pass0=round(m0, 3), pass1=round(m1, 3), per_task={k: float(np.mean(v)) for k, v in per.items()})
        print(f"{t:12s} {nj:5d} {nk:5d} {m0:8.2f} {m1:8.2f} {m1-m0:+6.2f}")
    def paired(a, b):
        com = [x for x in corr[a]["per_task"] if x in corr[b]["per_task"]]; d = np.array([100 * (corr[b]["per_task"][x] - corr[a]["per_task"][x]) for x in com]); nz = d[d != 0]
        rng = np.random.default_rng(7); null = (rng.choice([-1., 1.], size=(20000, len(nz))) * nz).mean(axis=1)
        return round(float(d.mean()), 3), round(float((np.abs(null) >= abs(nz.mean())).mean()), 4), len(com)
    print("\n修正后的配对差(DIRTY35 口径,配对符号翻转置换):")
    pairs = {}
    for lab, a, b in [("B s5 − init_d24", "x3_init_d24", "x3b_s5"), ("B s1 − init_d24", "x3_init_d24", "x3b_s1"), ("A s4 − init_d24", "x3_init_d24", "x3a_s4"), ("A s1 − init_d24", "x3_init_d24", "x3a_s1"), ("A s4 − x3_init", "x3_init", "x3a_s4"), ("B s5 − A s4", "x3a_s4", "x3b_s5")]:
        d, p, n = paired(a, b); pairs[lab] = dict(delta_pp=d, p=p, n=n); print(f"  {lab:18s} {d:+6.2f}pp p={p} n={n}")
    json.dump(dict(stats=stats, counterfactual=corr, pairs_after_fix=pairs), open(f"{ST}/runs/analysis/phase13/pandas_shortcut.json", "w"), ensure_ascii=False, indent=1, default=float)
    print("P13_PANDAS_DONE")
if __name__ == "__main__": main()
