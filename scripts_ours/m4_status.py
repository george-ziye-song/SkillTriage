#!/usr/bin/env python3
"""M4 状态提取:把某个 skill 版本的 k=8 重跑目录汇总成 per-task 状态 json(M3 的输入)。

用法: python m4_status.py --side runs/rerun/<tag> --out runs/labels/status_<tag>.json
"""
import argparse, glob, json, os

ap = argparse.ArgumentParser()
ap.add_argument("--side", required=True)
ap.add_argument("--out", required=True)
a = ap.parse_args()

acc = {}
for f in sorted(glob.glob(os.path.join(a.side, "k*", "results.jsonl"))):
    for line in open(f):
        r = json.loads(line)
        acc.setdefault(str(r["id"]), []).append(int(float(r["hard"])))
tasks = [{"id": t, "pass_before": f"{sum(v)}/{len(v)}", "rate": round(sum(v) / len(v), 3)}
         for t, v in sorted(acc.items())]
os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
json.dump({"side": a.side, "k": max(len(v) for v in acc.values()), "tasks": tasks},
          open(a.out, "w"), indent=1)
print(f"{a.out}: {len(tasks)} tasks, mean rate "
      f"{round(sum(t['rate'] for t in tasks)/len(tasks), 4)}")
