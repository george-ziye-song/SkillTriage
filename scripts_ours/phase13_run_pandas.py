#!/usr/bin/env python3
"""phase13 §2.1:装了 pandas 之后重跑 Phase 12 的 2×2 + x5。6 格 + 消融 4 格 = 10 格 × 280 × 8 = 22,400 次采样。
与 phase12_run_x4.py 逐项一致,只改:代码用 runs/repo_sandbox(输入沙箱)、tag 加 p、开跑前/每格后数据集门、
server 由本脚本管理(4B@GPU_a:8006, 9B@GPU_b:8007;x5p 跑完停 9B、同卡换 4B:8008 一起跑 x4p)。
采集顺序:x4p 四格外层 k 内层格(与 Phase 12 完全一样);x5p 两格同法在 9B 上并行。
用法:phase13_run_pandas.py --gpus 3 5
"""
from __future__ import annotations
import argparse, glob, json, os, queue, subprocess, sys, threading, time
ST = "/remote-home/ziyesong/SkillTriage"; PY = f"{ST}/venv/bin/python"; VPY = "/remote-home/share/data116/ziyesong/miniconda3/envs/oprd_repro/bin/python"
SKILLOPT = f"{ST}/runs/repo_sandbox"; MODELS = "/remote-home/ziyesong/models"
EXPECT = 280; MAXFAIL = 14; LOCK = threading.Lock(); DONE = []; STOP = threading.Event()
X4 = ["x4p_single_noskill", "x4p_single_init", "x4p_multi_noskill", "x4p_multi_init",
      "x13_A_end", "x13_B_end", "x13_A_plus_fences", "x13_B_minus_fences"]   # 后 4 格 = decision §一 静态消融(multi),与 x4p_multi_init 同场交错
X5 = ["x5p_single_noskill_9b", "x5p_single_init_9b"]
def log(m):
    with LOCK: print(f"[{time.strftime('%m-%d %H:%M:%S')}] {m}", flush=True)
def gate(where):
    r = subprocess.run(["bash", f"{ST}/scripts_ours/dataset_gate.sh"], capture_output=True, text=True)
    if r.returncode != 0:
        log(f"**数据集门未过({where})**:{r.stdout.strip()[-200:]}"); STOP.set(); open(f"{ST}/runs/x13/X13_STOP", "w").write(where); return False
    return True
def start_server(gpu, port, model):
    short = model.split("/")[-1]
    cmd = [VPY, "-m", "vllm.entrypoints.openai.api_server", "--model", f"{MODELS}/{short}", "--served-model-name", model, "--host", "127.0.0.1", "--port", str(port),
           "--max-model-len", "131072", "--gpu-memory-utilization", "0.90"] + ([os.environ["PREFIX_FLAG"]] if os.environ.get("PREFIX_FLAG") else [])   # Phase 17:PREFIX_FLAG=--enable-prefix-caching
    env = dict(os.environ, CUDA_VISIBLE_DEVICES=str(gpu)); env.pop("http_proxy", None); env.pop("https_proxy", None)
    p = subprocess.Popen(cmd, stdout=open(f"{ST}/runs/logs/x13_vllm_{port}.log", "w"), stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, env=env, start_new_session=True)
    open(f"{ST}/runs/x13/vllm_{port}.pid", "w").write(str(p.pid)); log(f"起 {short} @GPU{gpu}:{port} pid={p.pid}"); return p
def stop_server(p, port):
    try: p.terminate(); p.wait(60)
    except Exception: p.kill()
    try: os.remove(f"{ST}/runs/x13/vllm_{port}.pid")
    except Exception: pass
    log(f"停 :{port}"); time.sleep(20)
def wait_server(port, timeout=2400):
    t0 = time.time()
    while time.time() - t0 < timeout:
        r = subprocess.run(["curl", "-s", "--noproxy", "*", "--max-time", "3", f"http://127.0.0.1:{port}/v1/models"], capture_output=True)
        if r.returncode == 0 and b"Qwen" in r.stdout: return True
        time.sleep(15)
    return False
def run_one(tag, k, port, man):
    out = f"{ST}/runs/rerun/{tag}/k{k}"
    if os.path.exists(f"{out}/eval_summary.json"): return "skip"
    c = man["cells"][tag]; env = dict(os.environ)
    env.update(TARGET_QWEN_CHAT_BASE_URL=f"http://127.0.0.1:{port}/v1", QWEN_CHAT_API_KEY="dummy", TARGET_QWEN_CHAT_TEMPERATURE="0.7", no_proxy="127.0.0.1,localhost", NO_PROXY="127.0.0.1,localhost")
    opts = ("model.optimizer_backend=qwen_chat model.target_backend=qwen_chat "
            f"model.optimizer=Qwen/Qwen3.5-9B model.target={c['target']} "
            "model.qwen_chat_thinking_mode=disabled model.target_qwen_chat_thinking_mode=disabled model.optimizer_qwen_chat_thinking_mode=disabled "
            f"env.split_dir={man['split']} env.data_root={man['data_root']} env.mode={c['mode']} env.max_turns={c['max_turns']} env.out_root={out}").split()
    cmd = [PY, f"{SKILLOPT}/scripts/eval_only.py", "--config", f"{SKILLOPT}/configs/spreadsheetbench/default.yaml", "--skill", c["skill"], "--split", "test", "--cfg-options"] + opts
    with open(f"{ST}/runs/logs/x13_{tag}_k{k}.log", "w") as fh: subprocess.run(cmd, stdout=fh, stderr=subprocess.STDOUT, env=env)
    rj = f"{out}/results.jsonl"; n = sum(1 for _ in open(rj)) if os.path.exists(rj) else 0
    if n != EXPECT: subprocess.run(["rm", "-rf", out]); return f"purge(行数 {n})"
    bad = sum(1 for l in open(rj) if any(m in l for m in ("task-timeout", "llm-call-failed", "Connection reset", "Broken pipe", "chat call failed")))
    if bad > MAXFAIL: subprocess.run(["rm", "-rf", out]); return f"purge(infra {bad})"
    ps = sorted(glob.glob(f"{out}/predictions/*/target_system_prompt.txt"))
    if ps:
        has = "## Skill" in open(ps[0]).read()
        if has != c["expect_skill_section"]: return f"PROMPT_MISMATCH(含##Skill={has},预期={c['expect_skill_section']})"
    try: h = json.load(open(f"{out}/eval_summary.json")).get("hard")
    except Exception: h = None
    return f"ok hard={h} infra={bad}"
def worker(port, q, man, name):
    log(f"worker {name} @:{port} 开始")
    while not STOP.is_set():
        try: k, tag = q.get_nowait()
        except queue.Empty: return
        t0 = time.time(); st = run_one(tag, k, port, man); log(f"  {tag} k{k} @:{port} -> {st}  ({time.time()-t0:.0f}s)")
        with LOCK: DONE.append((tag, k, st))
        q.task_done()
        if not gate(f"{tag} k{k} 之后"): return
def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--gpus", nargs=2, type=int, required=True); ap.add_argument("--kmax", type=int, default=8); a = ap.parse_args()
    man = json.load(open(f"{ST}/runs/x13/manifest.json")); ga, gb = a.gpus
    if not gate("开跑前"): sys.exit(2)
    for g in (ga, gb): subprocess.run(["bash", f"{ST}/scripts_ours/gpu_release.sh", str(g)])
    time.sleep(5)
    s4 = start_server(ga, 8006, "Qwen/Qwen3.5-4B"); s9 = start_server(gb, 8007, "Qwen/Qwen3.5-9B")
    q4, q9 = queue.Queue(), queue.Queue()
    for k in range(1, a.kmax + 1):
        for t in X4: q4.put((k, t))
        for t in X5: q9.put((k, t))
    log(f"队列 x4p {q4.qsize()} / x5p {q9.qsize()} 个 (格,k)")
    def side_a():
        if not wait_server(8006): log(":8006 起服超时"); STOP.set(); return
        worker(8006, q4, man, "4B-a")
    def side_b():
        if not wait_server(8007): log(":8007 起服超时"); STOP.set(); return
        worker(8007, q9, man, "9B")
        stop_server(s9, 8007)
        if STOP.is_set(): return
        s4b = start_server(gb, 8008, "Qwen/Qwen3.5-4B")
        if not wait_server(8008): log(":8008 起服超时"); STOP.set(); return
        worker(8008, q4, man, "4B-b"); stop_server(s4b, 8008)
    ta, tb = threading.Thread(target=side_a, daemon=True), threading.Thread(target=side_b, daemon=True); ta.start(); tb.start(); ta.join(); tb.join()
    stop_server(s4, 8006)
    for port in (8007, 8008):
        f = f"{ST}/runs/x13/vllm_{port}.pid"
        if os.path.exists(f):
            try: os.kill(int(open(f).read()), 15)
            except Exception: pass
    ok = sum(1 for _, _, s in DONE if s.startswith("ok") or s == "skip")
    json.dump([{"cell": c, "k": k, "status": s} for c, k, s in DONE], open(f"{ST}/runs/x13/collect_log.json", "w"), ensure_ascii=False, indent=1)
    gate("全部跑完")
    log(f"完成 {ok}/{len(DONE)};STOP={STOP.is_set()}")
    log("X13_STOPPED" if STOP.is_set() else "X13_COLLECT_DONE")
if __name__ == "__main__": main()
