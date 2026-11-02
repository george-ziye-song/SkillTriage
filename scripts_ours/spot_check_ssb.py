#!/usr/bin/env python3
"""SSB 输出抽样复核(2026-09-24 审计)。固定种子,从各阶段的 tag 里随机抽 (tag,k,题),对每条:
  1 打印 results.jsonl 里的 hard/ok/fail_reason;
  2 用上游 evaluator.compare_workbooks 把 predictions/<题>/1_pred.xlsx 与**当前数据集**(已核对 pristine)的 golden 独立重比;
  3 打印 golden vs pred 在 answer_position 头几个格子的原始值,肉眼可看;
  4 打印 code.py 前几行。
重比结论与 jsonl 的 hard 不一致 → 标 MISMATCH。"""
import glob, json, os, random, sys
sys.path.insert(0, "/remote-home/ziyesong/SkillTriage/downloads/repos/SkillOpt")
import openpyxl
from skillopt.envs.spreadsheetbench.evaluator import compare_workbooks, _generate_cell_names
ST = "/remote-home/ziyesong/SkillTriage"
DS = f"{ST}/downloads/datasets/SpreadsheetBench/spreadsheetbench_verified_400"
META = {str(r["id"]): r for r in json.load(open(f"{DS}/dataset.json"))}
INFRA = ("task-timeout", "llm-call-failed", "Connection reset", "Broken pipe", "chat call failed")
TAGS = ["ssb_init", "ssb2_0009", "x2_init", "x2_h3", "x3_init_d24", "x3_cand9", "x3a_s1", "x3a_s4",
        "x3b_s1", "x3b_s5", "x4_multi_init", "x4_multi_noskill", "x4_single_init", "x5_single_init_9b"]
rng = random.Random(20260924)
rows = []
for t in TAGS:
    fs = sorted(glob.glob(f"{ST}/runs/rerun/{t}/k*/results.jsonl"))
    if not fs: print(f"[跳过] {t} 无数据"); continue
    f = rng.choice(fs)
    rs = [json.loads(l) for l in open(f)]
    want = rng.choice(["1", "0"])
    pool = [r for r in rs if str(r["hard"]).strip() == want and not any(m in str(r.get("fail_reason", "")) for m in INFRA)]
    r = rng.choice(pool); rows.append((t, f.split("/")[-2], r))
mism = 0
for t, k, r in rows:
    tid = str(r["id"]); m = META[tid]
    pdir = f"{ST}/runs/rerun/{t}/{k}/predictions/{tid}"
    pred = f"{pdir}/1_pred.xlsx"; gold = f"{DS}/spreadsheet/{tid}/1_{tid}_golden.xlsx"
    hard = str(r["hard"]).strip() in ("1", "1.0", "True")
    ap = m["answer_position"]; asheet = m.get("answer_sheet", "")
    ap_eval = f"{asheet}!{ap}" if (ap and asheet and "!" not in ap) else ap   # 与 rollout.py:233-236 完全一致
    ok, msg = compare_workbooks(gold, pred, ap_eval)
    flag = "" if ok == hard else "  ← **MISMATCH**"; mism += (ok != hard)
    print(f"\n### {t}/{k} 题 {tid} [{m['instruction_type']}] jsonl: hard={int(hard)} ok={r['ok']} phase={r['phase']} fail='{str(r.get('fail_reason',''))[:50]}'")
    print(f"    独立重比: {'通过' if ok else '不通过'} ({msg[:70]}){flag}")
    try:
        wg = openpyxl.load_workbook(gold, data_only=True)
        scr = ap_eval.split(",")[0].strip()
        if "!" in scr: sh, rg = scr.split("!", 1); sh = sh.strip().strip("'\""); rg = rg.strip().strip("'\"")
        else: sh, rg = wg.sheetnames[0], scr
        wp = openpyxl.load_workbook(pred, data_only=True) if os.path.exists(pred) else None
        cells = _generate_cell_names(rg)[:4]
        gv = [wg[sh][c].value if sh in wg.sheetnames else "<无表>" for c in cells]
        pv = [(wp[sh][c].value if (wp and sh in wp.sheetnames) else "<无表/无文件>") for c in cells]
        print(f"    答案区 {sh}!{rg} 前 {len(cells)} 格  golden={gv}\n" + " " * 44 + f"pred  ={pv}")
    except Exception as e: print(f"    读表异常: {e}")
    cp = f"{pdir}/code.py"
    if os.path.exists(cp):
        src = [l for l in open(cp, errors="ignore").read().splitlines() if l.strip() and not l.strip().startswith("#")]
        print("    code.py: " + " | ".join(s.strip()[:60] for s in src[:4]) + f"  … 共 {len(src)} 行")
    else: print("    (无 code.py)")
print(f"\n抽样 {len(rows)} 条,独立重比与 jsonl 不一致 {mism} 条")
