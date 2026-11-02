#!/usr/bin/env python3
"""Phase 15 §二 k-sweep:候选与 parent 在 selection split 上新采 k=32,同会话按 k 外层、skill 内层交错;每个 (skill,k) 单元记 墙钟 + vLLM token 增量。
用法:phase15_ksweep.py --bench ssb|lm --port 8102 [--ks 1-32] [--tags ...]
输出 runs/ksweep/<bench>/<tag>/k<i>/ ;成本 runs/ksweep/<bench>/cost.jsonl"""
import argparse, glob, json, os, re, subprocess, sys, time, urllib.request
ST = "/remote-home/ziyesong/SkillTriage"; PY = f"{ST}/venv/bin/python"; SB = f"{ST}/runs/repo_sandbox"
def skills(bench):
    S = {}
    if bench == "lm":
        S["init"] = f"{ST}/runs/evolve_r1/skills/skill_v0000.md"
        for r in ("r1", "r2", "r3"):
            for f in sorted(glob.glob(f"{ST}/runs/evolve_{r}/steps/step_*/candidate_skill.md")): S[f"{r}_{f.split('/')[-2].split('_')[1]}"] = f
    elif bench in ("sq", "sqho"):
        import hashlib
        S["init"] = f"{SB}/skillopt/envs/searchqa/skills/initial.md"; seen = {hashlib.md5(open(S["init"], "rb").read()).hexdigest()}
        for chain in sorted(glob.glob(f"{ST}/runs/x16/evolve_SQ_*")):
            cn = os.path.basename(chain).replace("evolve_", "")
            for f in sorted(glob.glob(f"{chain}/steps/step_*/candidate_skill.md")):
                h = hashlib.md5(open(f, "rb").read()).hexdigest()
                if h in seen: continue          # 候选文本重复(cache hit / 同一份 skill)只跑一次
                seen.add(h); S[f"{cn}_{f.split('/')[-2].split('_')[1]}"] = f
    else:
        S["init"] = f"{SB}/skillopt/envs/spreadsheetbench/skills/initial.md"
        for r in ("ssb", "ssb2"):
            for f in sorted(glob.glob(f"{ST}/runs/evolve_{r}/steps/step_*/candidate_skill.md")): S[f"{r}_{f.split('/')[-2].split('_')[1]}"] = f
        for c in ("A2", "B2", "A3", "B3"): S[f"x14_{c}_end"] = f"{ST}/runs/x14/evolve_{c}/skills/skill_v0012.md"
    return S
def metrics(port):
    try:
        txt = urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{port}/metrics"), timeout=5).read().decode()
        p = sum(float(m.group(1)) for m in re.finditer(r"^vllm:prompt_tokens_total\{[^}]*\}\s+([0-9.e+]+)", txt, re.M))
        g = sum(float(m.group(1)) for m in re.finditer(r"^vllm:generation_tokens_total\{[^}]*\}\s+([0-9.e+]+)", txt, re.M))
        n = sum(float(m.group(1)) for m in re.finditer(r"^vllm:request_success_total\{[^}]*\}\s+([0-9.e+]+)", txt, re.M))
        return dict(prompt=p, gen=g, req=n)
    except Exception as e: return dict(prompt=None, gen=None, req=None, err=str(e)[:60])
def run_unit(bench, tag, skill, k, port):
    out = f"{ST}/runs/ksweep/{bench}/{tag}/k{k}"
    if os.path.exists(f"{out}/eval_summary.json"): return "skip", 0, None
    env = dict(os.environ); env.update(TARGET_QWEN_CHAT_BASE_URL=f"http://127.0.0.1:{port}/v1", QWEN_CHAT_API_KEY="dummy", TARGET_QWEN_CHAT_TEMPERATURE="0.7", no_proxy="127.0.0.1,localhost", NO_PROXY="127.0.0.1,localhost")
    if bench == "ssb":
        cfg = f"{SB}/configs/spreadsheetbench/default.yaml"; n_exp = 40
        opts = ("model.optimizer_backend=qwen_chat model.target_backend=qwen_chat model.optimizer=Qwen/Qwen3.5-9B model.target=Qwen/Qwen3.5-4B model.qwen_chat_thinking_mode=disabled model.target_qwen_chat_thinking_mode=disabled model.optimizer_qwen_chat_thinking_mode=disabled "
                f"env.split_dir={ST}/runs/ssb_split_official env.data_root={ST}/downloads/datasets/SpreadsheetBench/spreadsheetbench_verified_400 env.mode=multi env.max_turns=30 env.out_root={out}").split()
    elif bench in ("sq", "sqho"):
        cfg = f"{SB}/configs/searchqa/default.yaml"; n_exp = 200 if bench == "sq" else 400
        split_dir = f"{ST}/runs/searchqa_split_official" if bench == "sq" else f"{ST}/runs/searchqa_split_ho400"
        opts = ("model.optimizer_backend=qwen_chat model.target_backend=qwen_chat model.optimizer=Qwen/Qwen3.5-9B model.target=Qwen/Qwen3.5-4B model.qwen_chat_thinking_mode=disabled model.target_qwen_chat_thinking_mode=disabled model.optimizer_qwen_chat_thinking_mode=disabled "
                f"env.split_mode=split_dir env.split_dir={split_dir} env.out_root={out}").split()
    else:
        cfg = f"{SB}/configs/livemathematicianbench/default.yaml"; n_exp = 17
        opts = ("model.optimizer_backend=qwen_chat model.target_backend=qwen_chat model.optimizer=Qwen/Qwen3.5-9B model.target=Qwen/Qwen3.5-4B model.qwen_chat_thinking_mode=disabled model.target_qwen_chat_thinking_mode=disabled model.optimizer_qwen_chat_thinking_mode=disabled "
                f"env.split_mode=split_dir env.split_dir={ST}/runs/livemath_split_official env.out_root={out}").split()
    m0 = metrics(port); t0 = time.time()
    with open(f"{ST}/runs/logs/ksweep_{bench}_{tag}_k{k}.log", "w") as fh:
        subprocess.run([PY, f"{SB}/scripts/eval_only.py", "--config", cfg, "--skill", skill, "--split", "test" if bench == "sqho" else "valid_seen", "--cfg-options"] + opts, stdout=fh, stderr=subprocess.STDOUT, env=env)
    dt = time.time() - t0; m1 = metrics(port)
    rj = f"{out}/results.jsonl"; n = sum(1 for _ in open(rj)) if os.path.exists(rj) else 0
    if n != n_exp: subprocess.run(["rm", "-rf", out]); return f"purge(行数 {n})", dt, None
    infra = sum(1 for l in open(rj) if any(x in l for x in ("task-timeout", "llm-call-failed", "Connection reset", "Broken pipe", "chat call failed")))
    cost = dict(bench=bench, tag=tag, k=k, wall_s=round(dt, 1), n_items=n, infra=infra, prompt_tokens=(m1["prompt"] - m0["prompt"]) if m0["prompt"] is not None and m1["prompt"] is not None else None,
                gen_tokens=(m1["gen"] - m0["gen"]) if m0["gen"] is not None and m1["gen"] is not None else None, requests=(m1["req"] - m0["req"]) if m0["req"] is not None and m1["req"] is not None else None, t_end=time.strftime("%m-%d %H:%M:%S"))
    with open(f"{ST}/runs/ksweep/{bench}/cost.jsonl", "a") as f: f.write(json.dumps(cost) + "\n")
    return f"ok infra={infra}", dt, cost
def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--bench", required=True); ap.add_argument("--port", type=int, required=True); ap.add_argument("--ks", default="1-32"); ap.add_argument("--tags", nargs="*")
    ap.add_argument("--states-json", help="Phase 17:[{tag,path}] 的 JSON,直接作为 tag→skill 表(跳过已完成的 (tag,k))"); ap.add_argument("--state-outer", action="store_true", help="状态在外层循环(每个状态先把 k 跑齐)")
    ap.add_argument("--shard", default=None, help="i/n:只跑状态列表里下标 ≡ i (mod n) 的状态(多 worker 分片)"); a = ap.parse_args()
    lo, hi = map(int, a.ks.split("-"))
    if a.states_json:
        _maxp = int(os.environ.get("TRUTH_MAX_PRIO", "3"))   # reply 10-15:V2(逐步 cand/parent,prio 4)不跑;默认只测 prio ≤3
        S = {x["tag"]: x["path"] for x in json.load(open(a.states_json)) if int(x.get("prio", 0)) <= _maxp}
        if a.shard: i, n = map(int, a.shard.split("/")); S = {t: p for j, (t, p) in enumerate(S.items()) if j % n == i}
    else: S = skills(a.bench)
    if a.tags: S = {t: S[t] for t in a.tags}
    if a.state_outer:
        os.makedirs(f"{ST}/runs/ksweep/{a.bench}", exist_ok=True); print(f"[{time.strftime('%m-%d %H:%M:%S')}] {a.bench}: {len(S)} 个 skill × k {lo}-{hi}(状态外层);server :{a.port}", flush=True)
        for tag, sk in S.items():
            for k in range(lo, hi + 1):
                if os.path.exists(f"{ST}/runs/ksweep/{a.bench}/{tag}/k{k}/results.jsonl"): continue
                st, dt, cost = run_unit(a.bench, tag, sk, k, a.port); print(f"[{time.strftime('%m-%d %H:%M:%S')}] {tag:14s} k{k} {st} {dt:.0f}s", flush=True)
        print(f"P15_KSWEEP_{a.bench.upper()}_DONE ks={a.ks} states={len(S)}", flush=True); return
    os.makedirs(f"{ST}/runs/ksweep/{a.bench}", exist_ok=True)
    print(f"[{time.strftime('%m-%d %H:%M:%S')}] {a.bench}: {len(S)} 个 skill × k {lo}-{hi};server :{a.port};/metrics {metrics(a.port)}", flush=True)
    for k in range(lo, hi + 1):
        if a.bench == "ssb" and subprocess.run(["bash", f"{ST}/scripts_ours/dataset_gate.sh"], capture_output=True).returncode != 0: print("**数据集门未过,停**", flush=True); sys.exit(2)
        for tag, sk in S.items():
            st, dt, cost = run_unit(a.bench, tag, sk, k, a.port)
            print(f"[{time.strftime('%m-%d %H:%M:%S')}] k{k} {tag:14s} {st} {dt:.0f}s" + (f" tok p={cost['prompt_tokens']:.0f} g={cost['gen_tokens']:.0f} req={cost['requests']:.0f}" if cost and cost.get("prompt_tokens") is not None else ""), flush=True)
    print(f"P15_KSWEEP_{a.bench.upper()}_DONE ks={a.ks}", flush=True)
if __name__ == "__main__": main()
