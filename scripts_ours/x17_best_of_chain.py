#!/usr/bin/env python3
"""E1 上线版:链末对所有接受态(含 init)在 val(valid_seen,sel_env_num 题)各采 k 次(默认 8),取严格最高者为 ours 终点(SkillOpt best_skill 规则,k=1 → k=8)。
用法:x17_best_of_chain.py <chain_dir> --bench ssb|sq --port <4B 端口> [--k 8] [--out best_k8.json]
接受态 = step_record.action 以 accept 开头 或 seg_keep 的步的 skills/skill_v{step}.md;init = skills/skill_v0000.md。评测目录 <chain_dir>/best_of_chain/<state>/k{i}。"""
import argparse, glob, json, os, subprocess, sys, collections
ST = "/remote-home/ziyesong/SkillTriage"; PY = f"{ST}/venv/bin/python"
ap = argparse.ArgumentParser(); ap.add_argument("chain"); ap.add_argument("--bench", required=True, choices=["ssb", "sq"]); ap.add_argument("--port", type=int, required=True); ap.add_argument("--k", type=int, default=8); ap.add_argument("--out", default="best_k8.json"); a = ap.parse_args()
chain = a.chain.rstrip("/"); cfg = json.load(open(f"{chain}/config.json")); sel_n = int(cfg.get("sel_env_num") or (40 if a.bench == "ssb" else 200))
states = [("init", f"{chain}/skills/skill_v0000.md")]
for f in sorted(glob.glob(f"{chain}/steps/step_*/step_record.json")):
    r = json.load(open(f)); st = r["step"]
    if str(r.get("action", "")).startswith("accept") or r.get("action") in ("seg_keep", "seg_rollback"): states.append((f"s{st:04d}", f"{chain}/skills/skill_v{st:04d}.md"))   # 段式:段末 keep 的 C3 与 rollback 后的落点(S0/C1/C2)都是链状态
import hashlib; seen = set(); uniq = []
for n, p in states:
    if not os.path.exists(p): continue
    h = hashlib.md5(open(p, "rb").read()).hexdigest()
    if h in seen: continue   # 回滚到 S0 等重复状态去重(保留先出现的)
    seen.add(h); uniq.append((n, p))
states = uniq
SB = f"{ST}/runs/x14/repo_bseg" if a.bench == "ssb" else f"{ST}/runs/repo_sandbox"
env = dict(os.environ, TARGET_QWEN_CHAT_BASE_URL=f"http://127.0.0.1:{a.port}/v1", QWEN_CHAT_API_KEY="dummy", TARGET_QWEN_CHAT_TEMPERATURE="0.7", no_proxy="127.0.0.1,localhost", NO_PROXY="127.0.0.1,localhost")
if a.bench == "ssb":
    cfgf = f"{SB}/configs/spreadsheetbench/default.yaml"; opts = f"model.optimizer_backend=qwen_chat model.target_backend=qwen_chat model.optimizer=Qwen/Qwen3.5-35B-A3B model.target=Qwen/Qwen3.5-4B model.qwen_chat_thinking_mode=disabled model.target_qwen_chat_thinking_mode=disabled model.optimizer_qwen_chat_thinking_mode=disabled env.split_dir={ST}/runs/ssb_split_official env.data_root={ST}/downloads/datasets/SpreadsheetBench/spreadsheetbench_verified_400 env.mode=multi env.max_turns=30 evaluation.sel_env_num={sel_n}".split()
else:
    cfgf = f"{SB}/configs/searchqa/default.yaml"; opts = f"model.optimizer_backend=qwen_chat model.target_backend=qwen_chat model.optimizer=Qwen/Qwen3.5-9B model.target=Qwen/Qwen3.5-4B model.qwen_chat_thinking_mode=disabled model.target_qwen_chat_thinking_mode=disabled model.optimizer_qwen_chat_thinking_mode=disabled env.split_mode=split_dir env.split_dir={ST}/runs/searchqa_split_official evaluation.sel_env_num={sel_n}".split()
def rates(rj):
    per = collections.defaultdict(list)
    for l in open(rj): r = json.loads(l); per[str(r["id"])].append(1.0 if str(r.get("hard", "0")).strip() in ("1", "1.0", "True") else 0.0)
    return per
scores = {}; detail = {}
from concurrent.futures import ThreadPoolExecutor
PAR = int(os.environ.get("BOC_DRAW_PARALLEL", "4"))
def draw(name, skill, i):
    out = f"{chain}/best_of_chain/{name}/k{i}"; os.makedirs(os.path.dirname(out), exist_ok=True)
    if not os.path.exists(f"{out}/eval_summary.json"):
        subprocess.run([PY, f"{SB}/scripts/eval_only.py", "--config", cfgf, "--skill", skill, "--split", "valid_seen", "--cfg-options"] + opts + [f"env.out_root={out}"], stdout=open(f"{out}.log", "w"), stderr=subprocess.STDOUT, env=env)
    return f"{out}/results.jsonl"
for name, skill in states:
    acc = collections.defaultdict(list)
    with ThreadPoolExecutor(max_workers=PAR) as ex: rjs = list(ex.map(lambda i: draw(name, skill, i), range(1, a.k + 1)))
    for rj in rjs:
        if os.path.exists(rj):
            for t, v in rates(rj).items(): acc[t].extend(v)
    per_task = {t: sum(v) / len(v) for t, v in acc.items() if v}; sc = sum(per_task.values()) / max(len(per_task), 1)
    scores[name] = sc; detail[name] = dict(score=round(sc, 4), n_tasks=len(per_task), draws=sum(len(v) for v in acc.values()), skill=skill)
    print(f"[best-of-chain] {name:6s} val×{a.k} = {sc:.4f} ({len(per_task)} 题)", flush=True)
best = states[0][0]
for name, _ in states[1:]:
    if scores[name] > scores[best]: best = name   # 严格 >
end = states[-1][0]
res = dict(chain=chain, bench=a.bench, k=a.k, states=[n for n, _ in states], scores=detail, best=best, best_skill=dict(states)[best], endpoint=end, endpoint_score=round(scores[end], 4), best_score=round(scores[best], 4), best_is_endpoint=(best == end))
json.dump(res, open(f"{chain}/{a.out}", "w"), indent=1, ensure_ascii=False); print(f"[best-of-chain] 终点 {end}({scores[end]:.4f}) → ours 终点 {best}({scores[best]:.4f}) → {chain}/{a.out}")
