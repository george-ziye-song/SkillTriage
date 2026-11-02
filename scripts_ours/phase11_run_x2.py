#!/usr/bin/env python3
"""phase11 §二 采集:七臂 × 44 题 × k=8 = 2464 rollout。

**采集顺序 = 外层 k、内层臂**(不是一臂跑完再跑下一臂)。
这样七臂的采集时间分布几乎重合,满足 directives §二 硬要求 2
"before/after 必须时间相邻"——Phase 10 已证明 3 天间隔会在 k=8 层上造出 6 道假阳。

每臂用**它自己那份 repo 副本**跑(prompt 已打补丁),上游 repo 一个字节不动。
"""
from __future__ import annotations
import glob, json, os, queue, subprocess, sys, threading, time

ST = "/remote-home/ziyesong/SkillTriage"
PY = f"{ST}/venv/bin/python"
PORTS = [8000, 8001, 8002, 8003]
ARMS = ["x2_init", "x2_base"] + [f"x2_s{i}" for i in (1,2,3,4,5)] + [f"x2_h{i}" for i in (1,2,3,4,5)]
EXPECT = 44
MAXFAIL = 2                      # infra 失败 > 2 行即 purge 重跑
LOCK = threading.Lock()
DONE = []


def log(msg):
    with LOCK:
        print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


def wait_server(port, timeout=1800):
    t0 = time.time()
    while time.time() - t0 < timeout:
        r = subprocess.run(["curl", "-s", "--noproxy", "*", "--max-time", "3",
                            f"http://127.0.0.1:{port}/v1/models"], capture_output=True)
        if r.returncode == 0 and b"Qwen" in r.stdout:
            return True
        time.sleep(15)
    return False


def run_one(arm, k, port, man):
    out = f"{ST}/runs/rerun/{arm}/k{k}"
    if os.path.exists(f"{out}/eval_summary.json"):
        return "skip"
    repo = man["arms"][arm]["repo"]
    env = dict(os.environ)
    env.update(TARGET_QWEN_CHAT_BASE_URL=f"http://127.0.0.1:{port}/v1",
               QWEN_CHAT_API_KEY="dummy",
               TARGET_QWEN_CHAT_TEMPERATURE="0.5",
               no_proxy="127.0.0.1,localhost", NO_PROXY="127.0.0.1,localhost")
    opts = ("model.optimizer_backend=qwen_chat model.target_backend=qwen_chat "
            "model.optimizer=Qwen/Qwen3.5-9B model.target=Qwen/Qwen3.5-4B "
            "model.qwen_chat_thinking_mode=disabled model.target_qwen_chat_thinking_mode=disabled "
            "model.optimizer_qwen_chat_thinking_mode=disabled "
            f"env.split_dir={ST}/runs/pc/minisplit "
            f"env.data_root={ST}/downloads/datasets/SpreadsheetBench/spreadsheetbench_verified_400 "
            f"env.out_root={out}").split()
    cmd = [PY, f"{repo}/scripts/eval_only.py",
           "--config", f"{repo}/configs/spreadsheetbench/default.yaml",
           "--skill", man["arms"][arm]["skill_path"], "--split", "test",
           "--cfg-options"] + opts
    lf = f"{ST}/runs/logs/x2_{arm}_k{k}.log"
    with open(lf, "w") as fh:
        subprocess.run(cmd, stdout=fh, stderr=subprocess.STDOUT, env=env, cwd=repo)
    rj = f"{out}/results.jsonl"
    n = sum(1 for _ in open(rj)) if os.path.exists(rj) else 0
    if n != EXPECT:
        subprocess.run(["rm", "-rf", out]); return f"purge(行数 {n})"
    bad = sum(1 for l in open(rj) if any(m in l for m in
              ("task-timeout", "llm-call-failed", "Connection reset", "Broken pipe", "chat call failed")))
    if bad > MAXFAIL:
        subprocess.run(["rm", "-rf", out]); return f"purge(infra {bad})"
    # ---- 运行时断言:实际送出的 system prompt 必须等于我们打补丁后的预期 ----
    # (教训:第一次跑时我把补丁打在 critical_rules.md 上,而该配置走的是 codegen_agent,
    #  用的是 codegen_system.md —— 补丁完全没生效,六个臂白跑。现在每臂第一个 k 都核对。)
    exp = (open(f"{repo}/skillopt/envs/spreadsheetbench/prompts/codegen_system.md").read()
           + "\n\n## Skill\n" + open(man["arms"][arm]["skill_path"]).read().strip())
    pd_ = sorted(glob.glob(f"{out}/predictions/*/target_system_prompt.txt"))
    if pd_:
        got = open(pd_[0]).read()
        if got.strip() != exp.strip():
            return f"PROMPT_MISMATCH(实际 {len(got)} 字符 vs 预期 {len(exp)} 字符)"
    try:
        h = json.load(open(f"{out}/eval_summary.json")).get("hard")
    except Exception:
        h = None
    return f"ok hard={h} infra={bad}"


def worker(port, q, man):
    if not wait_server(port):
        log(f":{port} 起服超时,该 worker 退出"); return
    log(f":{port} 就绪")
    while True:
        try:
            k, arm = q.get_nowait()
        except queue.Empty:
            return
        t0 = time.time()
        st = run_one(arm, k, port, man)
        log(f"  {arm} k{k} @:{port} -> {st}  ({time.time()-t0:.0f}s)")
        with LOCK:
            DONE.append((arm, k, st))
        q.task_done()


def main():
    man = json.load(open(f"{ST}/runs/x2/manifest.json"))
    q = queue.Queue()
    for k in range(1, 9):              # 外层 k
        for arm in ARMS:               # 内层臂 → 时间相邻
            q.put((k, arm))
    log(f"队列 {q.qsize()} 个 (臂,k) 任务;{len(PORTS)} 个 worker")
    ths = [threading.Thread(target=worker, args=(p, q, man), daemon=True) for p in PORTS]
    for t in ths: t.start()
    for t in ths: t.join()
    ok = sum(1 for _, _, s in DONE if s.startswith("ok") or s == "skip")
    log(f"完成 {ok}/{len(DONE)};失败/purge {len(DONE)-ok}")
    json.dump([{"arm": a, "k": k, "status": s} for a, k, s in DONE],
              open(f"{ST}/runs/x2/collect_log.json", "w"), ensure_ascii=False, indent=1)
    log("X2_COLLECT_DONE")


if __name__ == "__main__":
    main()
