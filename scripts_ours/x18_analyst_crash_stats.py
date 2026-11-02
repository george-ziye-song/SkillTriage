#!/usr/bin/env python3
"""analyst_crash.jsonl 按原因分类(prompt 超长 / 超时 / 连接失败 / 其它),给 phase18 的 confound 报告用。用法:x18_analyst_crash_stats.py <evolve_dir>..."""
import json, sys, collections
for d in sys.argv[1:]:
    c = collections.Counter(); n = 0
    try:
        for l in open(f"{d}/analyst_crash.jsonl"):
            try: e = json.loads(l)
            except Exception: continue
            n += 1; t = e.get("exc", "")
            if "maximum context length" in t: c["prompt超长(原版也会)"] += 1
            elif "timed out" in t: c["optimizer超时"] += 1
            elif "request failed" in t or "Connection refused" in t or "Remote end closed" in t: c["连接失败(35B重启窗口)"] += 1
            elif "AttributeError" in t or "TypeError" in t or "KeyError" in t: c["代码异常"] += 1
            else: c["其它"] += 1
    except FileNotFoundError: pass
    print(f"{d.rstrip('/').split('/')[-1]}: 共 {n} 个 analyst minibatch 丢失 → {dict(c)}")
