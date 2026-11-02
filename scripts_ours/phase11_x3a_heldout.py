#!/usr/bin/env python3
"""phase11 §三:臂A 三个被接受链状态的 held-out 评测(280 题 × k=8,T=0.7)。

臂A 在干净 infra 下 12 步里接受了 3 个(step 1/2/4),gate 分数 0.15→0.225→0.275,
而历史那轮是 16/16 全拒。但 gate 只看 40 题的 selection split,**要知道这 3 个改动
是不是真的好,必须看 held-out**。before 用本轮新鲜的 `x3_init`(同温同期,已 k8/8)。

顺序:**终点 v0004 排最前**(最有信息量:若终点相对 init 无增益,中间态基本不用看),
再 v0002、v0001。仍按"外层 k、内层状态"交错,保证三个状态时间匹配。
"""
from __future__ import annotations
import argparse, glob, json, os, queue, subprocess, sys, threading, time

ST = "/remote-home/ziyesong/SkillTriage"
PY = f"{ST}/venv/bin/python"
SKILLOPT = f"{ST}/downloads/repos/SkillOpt"
EXPECT, MAXFAIL = 280, 14
LOCK = threading.Lock(); DONE = []
STATES = [("x3a_s4", "skill_v0004.md"), ("x3a_s2", "skill_v0002.md"), ("x3a_s1", "skill_v0001.md")]


def log(m):
    with LOCK: print(f"[{time.strftime('%H:%M:%S')}] {m}", flush=True)


def wait_server(port, timeout=2400):
    t0 = time.time()
    while time.time() - t0 < timeout:
        r = subprocess.run(["curl","-s","--noproxy","*","--max-time","3",
                            f"http://127.0.0.1:{port}/v1/models"], capture_output=True)
        if r.returncode == 0 and b"Qwen" in r.stdout: return True
        time.sleep(15)
    return False


def run_one(tag, skill, k, port):
    out = f"{ST}/runs/rerun/{tag}/k{k}"
    if os.path.exists(f"{out}/eval_summary.json"): return "skip"
    env = dict(os.environ)
    env.update(TARGET_QWEN_CHAT_BASE_URL=f"http://127.0.0.1:{port}/v1", QWEN_CHAT_API_KEY="dummy",
               TARGET_QWEN_CHAT_TEMPERATURE="0.7", no_proxy="127.0.0.1,localhost", NO_PROXY="127.0.0.1,localhost")
    opts = ("model.optimizer_backend=qwen_chat model.target_backend=qwen_chat "
            "model.optimizer=Qwen/Qwen3.5-9B model.target=Qwen/Qwen3.5-4B "
            "model.qwen_chat_thinking_mode=disabled model.target_qwen_chat_thinking_mode=disabled "
            "model.optimizer_qwen_chat_thinking_mode=disabled "
            f"env.split_dir={ST}/runs/ssb_split_official "
            f"env.data_root={ST}/downloads/datasets/SpreadsheetBench/spreadsheetbench_verified_400 "
            f"env.out_root={out}").split()
    cmd = [PY, f"{SKILLOPT}/scripts/eval_only.py", "--config",
           f"{SKILLOPT}/configs/spreadsheetbench/default.yaml",
           "--skill", f"{ST}/runs/evolve_x3a/skills/{skill}", "--split", "test", "--cfg-options"] + opts
    with open(f"{ST}/runs/logs/x3a_{tag}_k{k}.log", "w") as fh:
        subprocess.run(cmd, stdout=fh, stderr=subprocess.STDOUT, env=env)
    rj = f"{out}/results.jsonl"
    n = sum(1 for _ in open(rj)) if os.path.exists(rj) else 0
    if n != EXPECT:
        subprocess.run(["rm","-rf",out]); return f"purge(行数 {n})"
    bad = sum(1 for l in open(rj) if any(m in l for m in
              ("task-timeout","llm-call-failed","Connection reset","Broken pipe","chat call failed")))
    if bad > MAXFAIL:
        subprocess.run(["rm","-rf",out]); return f"purge(infra {bad})"
    try: h = json.load(open(f"{out}/eval_summary.json")).get("hard")
    except Exception: h = None
    return f"ok hard={h} infra={bad}"


def worker(port, q):
    if not wait_server(port): log(f":{port} 起服超时"); return
    log(f":{port} 就绪")
    while True:
        try: k, tag, skill = q.get_nowait()
        except queue.Empty: return
        t0 = time.time(); st = run_one(tag, skill, k, port)
        log(f"  {tag} k{k} -> {st}  ({time.time()-t0:.0f}s)")
        with LOCK: DONE.append((tag, k, st))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ports", default="8000"); ap.add_argument("--kmax", type=int, default=8)
    a = ap.parse_args()
    ports = [int(x) for x in a.ports.split(",")]
    q = queue.Queue()
    for k in range(1, a.kmax+1):
        for tag, skill in STATES: q.put((k, tag, skill))
    log(f"队列 {q.qsize()} 个 (状态,k);{len(ports)} 个 worker,端口 {ports}")
    ths = [threading.Thread(target=worker, args=(p,q), daemon=True) for p in ports]
    for t in ths: t.start()
    for t in ths: t.join()
    json.dump([{"state":c,"k":k,"status":s} for c,k,s in DONE],
              open(f"{ST}/runs/x3/heldout_log.json","w"), ensure_ascii=False, indent=1)
    log(f"完成 {sum(1 for _,_,s in DONE if s.startswith('ok') or s=='skip')}/{len(DONE)}")
    log("X3A_HELDOUT_DONE")


if __name__ == "__main__": main()
