#!/usr/bin/env python3
"""反事实:single 模式里因 `No module named 'pandas'` 挂掉的脚本,原封不动放到**装了 pandas 的解释器**里再跑一遍,
看有多少本来会通过。(2026-09-24 审计发现 venv 从未装 pandas,而 codegen_system.md 明说可用 pandas。)
- 只重跑 fail_reason 含 pandas 缺失的行;代码 = predictions/<id>/code.py 原文;路径注入逻辑与 executor.py 完全一致;
- 输入是 pristine _init.xlsx 的**临时拷贝**(沙箱),输出写临时目录;用上游 evaluator.compare_workbooks 判分;
- multi 模式无法反事实(对话会分叉),只统计。
"""
import glob, json, os, re, shutil, subprocess, sys, tempfile, textwrap, collections
from concurrent.futures import ProcessPoolExecutor
sys.path.insert(0, "/remote-home/ziyesong/SkillTriage/downloads/repos/SkillOpt")
from skillopt.envs.spreadsheetbench.evaluator import compare_workbooks
from skillopt.envs.spreadsheetbench.executor import RUNNER_TEMPLATE, _strip_path_assignments, generated_code_env
ST = "/remote-home/ziyesong/SkillTriage"
DS = f"{ST}/downloads/datasets/SpreadsheetBench/spreadsheetbench_verified_400"
PY = sys.argv[1] if len(sys.argv) > 1 else "/remote-home/share/data116/ziyesong/miniconda3/envs/lmmseval/bin/python"
TAGS = ["x4_single_noskill", "x4_single_init", "x5_single_noskill_9b", "x5_single_init_9b"]
META = {str(r["id"]): r for r in json.load(open(f"{DS}/dataset.json"))}

def run_one(job):
    try:
        return _run_one(job)
    except Exception as e:      # 与 harness 一致:评测阶段抛异常 = 该题挂("unexpected: ...")
        return dict(tag=job[0], k=job[1], id=job[2], ok=False, reason=f"unexpected: {type(e).__name__}: {str(e)[:50]}")

def _run_one(job):
    tag, k, tid = job
    m = META[tid]; ap = m["answer_position"]; sh = m.get("answer_sheet", "")
    ape = f"{sh}!{ap}" if (ap and sh and "!" not in ap) else ap
    code = open(f"{ST}/runs/rerun/{tag}/{k}/predictions/{tid}/code.py", errors="ignore").read()
    # 与 rollout.py:73 一致:glob *_init.xlsx;编号前缀不一定是 1
    inits = sorted(glob.glob(f"{DS}/spreadsheet/{tid}/*_init.xlsx"))
    if inits:
        src = inits[0]; gold = src.replace("_init.xlsx", "_golden.xlsx")
    else:   # rollout.py 的兜底:initial.xlsx + golden.xlsx
        src = f"{DS}/spreadsheet/{tid}/initial.xlsx"; gold = f"{DS}/spreadsheet/{tid}/golden.xlsx"
    with tempfile.TemporaryDirectory(prefix="pdcf_") as td:
        inp = os.path.join(td, os.path.basename(src)); shutil.copy2(src, inp)
        out = os.path.join(td, "1_pred.xlsx")
        indented = textwrap.indent(_strip_path_assignments(code), "    ")
        script = RUNNER_TEMPLATE.format(input_path=inp, output_path=out, user_code_indented=indented)
        runner = os.path.join(td, "runner.py"); open(runner, "w").write(script)
        try:
            p = subprocess.run([PY, runner], cwd=td, env=generated_code_env(td, td), capture_output=True, text=True, timeout=120)
            err = (p.stderr or "").strip().splitlines()[-1][:80] if p.returncode != 0 and p.stderr else ""
        except subprocess.TimeoutExpired:
            return dict(tag=tag, k=k, id=tid, ok=False, reason="timeout")
        if p.returncode != 0: return dict(tag=tag, k=k, id=tid, ok=False, reason=f"exec-error: {err}")
        if not os.path.exists(out): return dict(tag=tag, k=k, id=tid, ok=False, reason="no output")
        ok, msg = compare_workbooks(gold, out, ape)
        return dict(tag=tag, k=k, id=tid, ok=bool(ok), reason="" if ok else f"eval-mismatch: {msg[:60]}")

def main():
    jobs = []
    for tag in TAGS:
        for f in sorted(glob.glob(f"{ST}/runs/rerun/{tag}/k*/results.jsonl")):
            k = f.split("/")[-2]
            for l in open(f):
                r = json.loads(l)
                if "No module named 'pandas'" in str(r.get("fail_reason", "")) and os.path.exists(f"{ST}/runs/rerun/{tag}/{k}/predictions/{r['id']}/code.py"):
                    jobs.append((tag, k, str(r["id"])))
    print(f"待重跑 {len(jobs)} 个脚本(解释器 {PY})", flush=True)
    res = []
    with ProcessPoolExecutor(8) as ex:
        for i, r in enumerate(ex.map(run_one, jobs, chunksize=4)):
            res.append(r)
            if (i + 1) % 200 == 0: print(f"  {i+1}/{len(jobs)} 通过 {sum(x['ok'] for x in res)}", flush=True)
    json.dump(res, open(f"{ST}/runs/analysis/ssb_corruption_20260924/pandas_counterfactual.json", "w"), ensure_ascii=False, indent=0)
    print("\n=== 结果:装了 pandas 后,这些原本挂在 import 上的脚本有多少通过")
    for tag in TAGS:
        rs = [r for r in res if r["tag"] == tag]; okn = sum(r["ok"] for r in rs)
        reasons = collections.Counter(re.sub(r"value@.*", "value@…", r["reason"])[:40] for r in rs if not r["ok"])
        print(f"  {tag:22s} 重跑 {len(rs):4d} → 通过 {okn:3d} ({100*okn/max(1,len(rs)):.1f}%);其余主要败因 {reasons.most_common(3)}")
    print("PANDAS_CF_DONE")

if __name__ == "__main__":
    main()
