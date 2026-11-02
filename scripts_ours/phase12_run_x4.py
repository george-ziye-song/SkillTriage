#!/usr/bin/env python3
"""phase12:SSB 的 no-skill 2×2 采集。4 格 × 280 题 × k=8 = 8,960 次采样。

**采集顺序 = 外层 k、内层格**,四格在同一次连续会话里交错 —— Phase 10/11 已证明
3 天间隔会在 k=8 层上凭空造出 6 道假阳,时间匹配是硬要求。

**每个格子跑完第一个 k 就核对 system prompt**:no-skill 格不得出现 `## Skill` 段,
initial 格必须出现。`formal/phase0_plain.md` 记过"相对路径静默 fallback 到空技能"的坑,
Phase 11 §二 我又亲自踩过一次(补丁打错文件、六个臂差点白跑),所以这道断言必须有。
"""
from __future__ import annotations
import argparse, glob, json, os, queue, subprocess, sys, threading, time

ST = "/remote-home/ziyesong/SkillTriage"
PY = f"{ST}/venv/bin/python"
SKILLOPT = f"{ST}/downloads/repos/SkillOpt"
PORTS = [8004, 8005]
EXPECT = 280
MAXFAIL = 14                     # <5% 验收线:280*0.05 = 14
LOCK = threading.Lock()
DONE = []


def log(m):
    with LOCK:
        print(f"[{time.strftime('%H:%M:%S')}] {m}", flush=True)


def wait_server(port, timeout=2400):
    t0 = time.time()
    while time.time() - t0 < timeout:
        r = subprocess.run(["curl", "-s", "--noproxy", "*", "--max-time", "3",
                            f"http://127.0.0.1:{port}/v1/models"], capture_output=True)
        if r.returncode == 0 and b"Qwen" in r.stdout:
            return True
        time.sleep(15)
    return False


def run_one(tag, k, port, man):
    out = f"{ST}/runs/rerun/{tag}/k{k}"
    if os.path.exists(f"{out}/eval_summary.json"):
        return "skip"
    c = man["cells"][tag]
    env = dict(os.environ)
    env.update(TARGET_QWEN_CHAT_BASE_URL=f"http://127.0.0.1:{port}/v1",
               QWEN_CHAT_API_KEY="dummy", TARGET_QWEN_CHAT_TEMPERATURE="0.7",
               no_proxy="127.0.0.1,localhost", NO_PROXY="127.0.0.1,localhost")
    opts = ("model.optimizer_backend=qwen_chat model.target_backend=qwen_chat "
            "model.optimizer=Qwen/Qwen3.5-9B model.target=Qwen/Qwen3.5-4B "
            "model.qwen_chat_thinking_mode=disabled model.target_qwen_chat_thinking_mode=disabled "
            "model.optimizer_qwen_chat_thinking_mode=disabled "
            f"env.split_dir={ST}/runs/ssb_split_official "
            f"env.data_root={ST}/downloads/datasets/SpreadsheetBench/spreadsheetbench_verified_400 "
            f"env.mode={c['mode']} env.max_turns={c['max_turns']} "
            f"env.out_root={out}").split()
    cmd = [PY, f"{SKILLOPT}/scripts/eval_only.py",
           "--config", f"{SKILLOPT}/configs/spreadsheetbench/default.yaml",
           "--skill", c["skill"], "--split", "test", "--cfg-options"] + opts
    with open(f"{ST}/runs/logs/x4_{tag}_k{k}.log", "w") as fh:
        subprocess.run(cmd, stdout=fh, stderr=subprocess.STDOUT, env=env)
    rj = f"{out}/results.jsonl"
    n = sum(1 for _ in open(rj)) if os.path.exists(rj) else 0
    if n != EXPECT:
        subprocess.run(["rm", "-rf", out]); return f"purge(行数 {n})"
    bad = sum(1 for l in open(rj) if any(m in l for m in
              ("task-timeout", "llm-call-failed", "Connection reset", "Broken pipe", "chat call failed")))
    if bad > MAXFAIL:
        subprocess.run(["rm", "-rf", out]); return f"purge(infra {bad})"
    # ---- system prompt 断言 ----
    ps = sorted(glob.glob(f"{out}/predictions/*/target_system_prompt.txt"))
    if ps:
        sp = open(ps[0]).read()
        has = "## Skill" in sp
        if has != c["expect_skill_section"]:
            return f"PROMPT_MISMATCH(含##Skill={has},预期={c['expect_skill_section']})"
    try:
        h = json.load(open(f"{out}/eval_summary.json")).get("hard")
    except Exception:
        h = None
    return f"ok hard={h} infra={bad}"


def worker(port, q, man):
    if not wait_server(port):
        log(f":{port} 起服超时,worker 退出"); return
    log(f":{port} 就绪")
    while True:
        try:
            k, tag = q.get_nowait()
        except queue.Empty:
            return
        t0 = time.time()
        st = run_one(tag, k, port, man)
        log(f"  {tag} k{k} @:{port} -> {st}  ({time.time()-t0:.0f}s)")
        with LOCK:
            DONE.append((tag, k, st))
        q.task_done()


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--kmax", type=int, default=8)
    a = ap.parse_args()
    man = json.load(open(f"{ST}/runs/x4/manifest.json"))
    # single 格排在前面:更快,且最早回答"我们是不是复现错了"
    cells = ["x4_single_noskill", "x4_single_init", "x4_multi_noskill", "x4_multi_init"]
    q = queue.Queue()
    for k in range(1, a.kmax + 1):          # 外层 k
        for t in cells:                      # 内层格 → 时间交错
            q.put((k, t))
    log(f"队列 {q.qsize()} 个 (格,k);{len(PORTS)} 个 worker")
    ths = [threading.Thread(target=worker, args=(p, q, man), daemon=True) for p in PORTS]
    for t in ths: t.start()
    for t in ths: t.join()
    ok = sum(1 for _, _, s in DONE if s.startswith("ok") or s == "skip")
    log(f"完成 {ok}/{len(DONE)}")
    json.dump([{"cell": c, "k": k, "status": s} for c, k, s in DONE],
              open(f"{ST}/runs/x4/collect_log.json", "w"), ensure_ascii=False, indent=1)
    log("X4_COLLECT_DONE")


if __name__ == "__main__":
    main()
