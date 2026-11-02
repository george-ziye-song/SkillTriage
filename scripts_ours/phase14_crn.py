#!/usr/bin/env python3
"""verification §八 4:CRN(共同随机数)可行性。S = initial skill,C = 35B 臂 s1 skill;40 题(held-out 随机抽,seed 14)× 2 个采样 seed × 2 skill,single 模式(一次生成 + 沙箱执行 + 上游 evaluator)。
量:Var(X_C − X_S) 同 seed 配对 vs 跨 seed 配对;比值 <1 = CRN 有效。用法:phase14_crn.py --port 8030"""
import argparse, glob, json, os, random, re, shutil, subprocess, sys, tempfile, textwrap
import numpy as np
sys.path.insert(0, "/remote-home/ziyesong/SkillTriage/downloads/repos/SkillOpt")
from skillopt.envs.spreadsheetbench.evaluator import compare_workbooks
from skillopt.envs.spreadsheetbench.executor import RUNNER_TEMPLATE, _strip_path_assignments, generated_code_env
from openai import OpenAI
ST = "/remote-home/ziyesong/SkillTriage"; DS = f"{ST}/downloads/datasets/SpreadsheetBench/spreadsheetbench_verified_400"; PY = f"{ST}/venv/bin/python"
META = {str(r["id"]): r for r in json.load(open(f"{DS}/dataset.json"))}
SYS = open(f"{ST}/downloads/repos/SkillOpt/skillopt/envs/spreadsheetbench/prompts/codegen_system.md").read()
SKILLS = {"S_init": open(f"{ST}/downloads/repos/SkillOpt/skillopt/envs/spreadsheetbench/skills/initial.md").read(), "C_B_s1": open(f"{ST}/runs/evolve_x3b/skills/skill_v0001.md").read()}
def sysprompt(skill): return SYS + "\n\n## Skill\n" + skill      # 与 _build_system 一致
def user_prompt(tid):
    ps = glob.glob(f"{ST}/runs/rerun/x4p_single_init/k1/predictions/{tid}/target_user_prompt.txt"); return open(ps[0]).read() if ps else None
def run_code(tid, code):
    try:
        m = META[tid]; ap = m["answer_position"]; sh = m.get("answer_sheet", ""); ape = f"{sh}!{ap}" if (ap and sh and "!" not in ap) else ap
        inits = sorted(glob.glob(f"{DS}/spreadsheet/{tid}/*_init.xlsx")); src = inits[0] if inits else f"{DS}/spreadsheet/{tid}/initial.xlsx"
        gold = src.replace("_init.xlsx", "_golden.xlsx") if inits else f"{DS}/spreadsheet/{tid}/golden.xlsx"
        with tempfile.TemporaryDirectory(prefix="crn_") as td:
            inp = os.path.join(td, os.path.basename(src)); shutil.copy2(src, inp); out = os.path.join(td, "1_pred.xlsx"); runner = os.path.join(td, "runner.py")
            open(runner, "w").write(RUNNER_TEMPLATE.format(input_path=inp, output_path=out, user_code_indented=textwrap.indent(_strip_path_assignments(code), "    ")))
            try: p = subprocess.run([PY, runner], cwd=td, env=generated_code_env(td, td), capture_output=True, text=True, timeout=120)
            except subprocess.TimeoutExpired: return 0
            if p.returncode != 0 or not os.path.exists(out): return 0
            ok, _ = compare_workbooks(gold, out, ape); return int(bool(ok))
    except Exception: return 0
def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--port", type=int, required=True); ap.add_argument("--n", type=int, default=40); ap.add_argument("--seeds", nargs="+", type=int, default=[101, 202]); a = ap.parse_args()
    cli = OpenAI(base_url=f"http://127.0.0.1:{a.port}/v1", api_key="dummy")
    ids = sorted(json.loads(l)["id"] for l in open(f"{ST}/runs/rerun/x4p_single_init/k1/results.jsonl")); rng = random.Random(14); tasks = rng.sample([t for t in ids if user_prompt(t)], a.n)
    X = {}   # (skill, seed, task) -> 0/1
    for tid in tasks:
        up = user_prompt(tid)
        for sk, skill in SKILLS.items():
            for sd in a.seeds:
                r = cli.chat.completions.create(model="Qwen/Qwen3.5-4B", messages=[{"role": "system", "content": sysprompt(skill)}, {"role": "user", "content": up}], temperature=0.7, seed=sd, max_tokens=4096)
                txt = r.choices[0].message.content or ""; m = re.search(r"```(?:python)?\s*\n(.*?)```", txt, re.S); code = m.group(1) if m else txt
                X[(sk, sd, tid)] = run_code(tid, code)
        print(f"  {tid}: " + " ".join(f"{sk}/{sd}={X[(sk,sd,tid)]}" for sk in SKILLS for sd in a.seeds), flush=True)
    s0, s1 = a.seeds[:2]
    same = np.array([X[("C_B_s1", sd, t)] - X[("S_init", sd, t)] for t in tasks for sd in (s0, s1)], float)
    cross = np.array([X[("C_B_s1", s0, t)] - X[("S_init", s1, t)] for t in tasks] + [X[("C_B_s1", s1, t)] - X[("S_init", s0, t)] for t in tasks], float)
    rep_S = np.mean([X[("S_init", s0, t)] != X[("S_init", s1, t)] for t in tasks]); rep_C = np.mean([X[("C_B_s1", s0, t)] != X[("C_B_s1", s1, t)] for t in tasks])
    res = dict(n_tasks=len(tasks), seeds=a.seeds, pass_S=float(np.mean([X[("S_init", sd, t)] for t in tasks for sd in a.seeds])), pass_C=float(np.mean([X[("C_B_s1", sd, t)] for t in tasks for sd in a.seeds])),
               var_same_seed=float(same.var(ddof=1)), var_cross_seed=float(cross.var(ddof=1)), ratio=float(same.var(ddof=1) / max(1e-9, cross.var(ddof=1))), mean_diff_same=float(same.mean()), mean_diff_cross=float(cross.mean()),
               same_skill_flip_rate_S=float(rep_S), same_skill_flip_rate_C=float(rep_C), raw={f"{k[0]}|{k[1]}|{k[2]}": v for k, v in X.items()})
    print(f"\nCRN:同 seed 配对差方差 {res['var_same_seed']:.4f} vs 跨 seed {res['var_cross_seed']:.4f} → 比值 {res['ratio']:.3f}(<1 = CRN 有效);同 skill 换 seed 结果翻转率 S {rep_S:.2f} / C {rep_C:.2f};通过率 S {res['pass_S']:.3f} C {res['pass_C']:.3f}")
    os.makedirs(f"{ST}/runs/analysis/phase14", exist_ok=True); json.dump(res, open(f"{ST}/runs/analysis/phase14/crn.json", "w"), ensure_ascii=False, indent=1); print("P14_CRN_DONE")
if __name__ == "__main__": main()
