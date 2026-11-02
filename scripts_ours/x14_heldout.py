#!/usr/bin/env python3
"""Phase 14 held-out 审计:若干 (tag, skill 文件) 状态 + 同日 init,280 题 × k=8,multi 30,T=0.7,N 张卡各一个 4B server 并行。
外层 k、内层状态交错;开跑前/每格后/跑完数据集门;代码 runs/repo_sandbox。
用法:x14_heldout.py --gpus 0 2 3 --states x14_A2_end=/path/skill_v0012.md x14_B2_end=/path/... --init-tag x14_init_d26
"""
import argparse, glob, json, os, queue, subprocess, sys, threading, time
sys.path.insert(0, "/remote-home/ziyesong/SkillTriage/scripts_ours")
import phase13_run_pandas as R
ST = R.ST
def run_state(tag, skill, k, port):
    out = f"{ST}/runs/rerun/{tag}/k{k}"
    if os.path.exists(f"{out}/eval_summary.json"): return "skip"
    env = dict(os.environ); env.update(TARGET_QWEN_CHAT_BASE_URL=f"http://127.0.0.1:{port}/v1", QWEN_CHAT_API_KEY="dummy", TARGET_QWEN_CHAT_TEMPERATURE="0.7", no_proxy="127.0.0.1,localhost", NO_PROXY="127.0.0.1,localhost")
    opts = ("model.optimizer_backend=qwen_chat model.target_backend=qwen_chat model.optimizer=Qwen/Qwen3.5-9B model.target=Qwen/Qwen3.5-4B "
            "model.qwen_chat_thinking_mode=disabled model.target_qwen_chat_thinking_mode=disabled model.optimizer_qwen_chat_thinking_mode=disabled "
            f"env.split_dir={ST}/runs/ssb_split_official env.data_root={ST}/downloads/datasets/SpreadsheetBench/spreadsheetbench_verified_400 env.mode=multi env.max_turns=30 env.out_root={out}").split()
    cmd = [R.PY, f"{R.SKILLOPT}/scripts/eval_only.py", "--config", f"{R.SKILLOPT}/configs/spreadsheetbench/default.yaml", "--skill", skill, "--split", "test", "--cfg-options"] + opts
    with open(f"{ST}/runs/logs/x14ho_{tag}_k{k}.log", "w") as fh: subprocess.run(cmd, stdout=fh, stderr=subprocess.STDOUT, env=env)
    rj = f"{out}/results.jsonl"; n = sum(1 for _ in open(rj)) if os.path.exists(rj) else 0
    if n != R.EXPECT: subprocess.run(["rm", "-rf", out]); return f"purge(行数 {n})"
    bad = sum(1 for l in open(rj) if any(m in l for m in ("task-timeout", "llm-call-failed", "Connection reset", "Broken pipe", "chat call failed")))
    if bad > R.MAXFAIL: subprocess.run(["rm", "-rf", out]); return f"purge(infra {bad} > {R.MAXFAIL})"
    ps = sorted(glob.glob(f"{out}/predictions/*/target_system_prompt.txt"))
    if ps and ("## Skill" not in open(ps[0]).read()): return "PROMPT_MISMATCH(无 ## Skill)"
    try: h = json.load(open(f"{out}/eval_summary.json")).get("hard")
    except Exception: h = None
    return f"ok hard={h} infra={bad}"
def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--gpus", nargs="+", type=int, required=True); ap.add_argument("--states", nargs="+", required=True, help="tag=skill_path")
    ap.add_argument("--init-tag", required=True); ap.add_argument("--kmax", type=int, default=8); ap.add_argument("--marker", default="X14_HELDOUT"); ap.add_argument("--maxfail", type=int, default=None, help="infra 行数上限(默认 14 = 5%);超长 skill 的臂 task-timeout 多,可放宽到 28"); a = ap.parse_args()
    if a.maxfail is not None: R.MAXFAIL = a.maxfail
    states = [(s.split("=", 1)[0], s.split("=", 1)[1]) for s in a.states] + [(a.init_tag, f"{R.SKILLOPT}/skillopt/envs/spreadsheetbench/skills/initial.md")]
    for t, s in states: assert os.path.exists(s), s
    if not R.gate("审计开跑前"): sys.exit(2)
    for g in a.gpus: subprocess.run(["bash", f"{ST}/scripts_ours/gpu_release.sh", str(g)], capture_output=True)
    _pb = int(os.environ.get("HO_PORT_BASE", "8020")); servers = {_pb + i: (g, R.start_server(g, _pb + i, "Qwen/Qwen3.5-4B")) for i, g in enumerate(a.gpus)}   # 10-22:HO_PORT_BASE 让两套 held-out 并行时端口不撞
    q = queue.Queue()
    for k in range(1, a.kmax + 1):
        for t, s in states: q.put((k, t, s))
    R.log(f"held-out 队列 {q.qsize()} 个 (状态,k):{[t for t,_ in states]};{len(servers)} 个 4B worker")
    def worker(port):
        if not R.wait_server(port): R.log(f":{port} 起服超时"); R.STOP.set(); return
        while not R.STOP.is_set():
            try: k, t, s = q.get_nowait()
            except queue.Empty: return
            t0 = time.time(); st = run_state(t, s, k, port); R.log(f"  {t} k{k} @:{port} -> {st} ({time.time()-t0:.0f}s)")
            with R.LOCK: R.DONE.append((t, k, st))
            if not R.gate(f"{t} k{k} 之后"): return
    ths = [threading.Thread(target=worker, args=(p,), daemon=True) for p in servers]
    for th in ths: th.start()
    for th in ths: th.join()
    for port, (g, p) in servers.items(): R.stop_server(p, port)
    R.gate("审计跑完"); json.dump([{"state": t, "k": k, "status": s} for t, k, s in R.DONE], open(f"{ST}/runs/x14/heldout_log_{int(time.time())}.json", "w"), ensure_ascii=False, indent=1)
    R.log(f"完成 {sum(1 for _,_,s in R.DONE if s.startswith('ok') or s=='skip')}/{len(R.DONE)};STOP={R.STOP.is_set()}"); R.log(f"{a.marker}_{'STOPPED' if R.STOP.is_set() else 'DONE'}")
if __name__ == "__main__": main()
