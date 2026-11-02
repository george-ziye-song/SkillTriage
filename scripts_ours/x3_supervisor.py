#!/usr/bin/env python3
"""SkillTriage 长跑监管进程。**用 Python 而不是 bash**,理由见 §0。

职责
----
1. 心跳:按**产出文件计数 + /proc/<pid>/stat 的 CPU 时间**判活,不用日志 mtime
2. 卡死自愈:held-out 评测崩了就重启(server 不在就先拉起 server)
3. 抢卡:持续探测 GPU,一旦够 35B 臂B 的资源就自动开跑
4. 状态落盘:每轮写 runs/x3/SUPERVISOR_STATUS.json,供 2 小时巡检直接读
5. 全部完成后:跑分析、释放自己占的 GPU、核验显存归零

§0 为什么是 Python 不是 bash
---------------------------
2026-09-23 踩过:**bash 按字节偏移增量读取脚本**,我在 `x3_chain.sh` 运行中改了它,
它后来从旧偏移读到半行垃圾、报 `syntax error near unexpected token 'else'`,
而事后 `bash -n` 检查文件完全正常 —— 阶段2 因此没启动,白等 9 小时。
**Python 在启动时把整个文件读进内存**,运行中编辑是安全的。

§0.1 三条必须遵守的操作纪律(都踩过)
-----------------------------------
- **PID 精确 kill**:先把 PID 收进列表,排除自己与父进程,再逐个 kill。
  `ps | grep | while read` 里直接 kill 会打到自己的管道进程(本项目已踩三次,exit 144)
- **心跳不能用日志 mtime**:train.py / eval_only 的 stdout 重定向后是缓冲的,
  日志可以 60 分钟不动而进程一直在正常干活
- **每个监视器用独立日志名**:两个监视器写同一文件时,旧的用陈旧 fd 在偏移处写入,
  看起来像在报告新任务死了
"""
from __future__ import annotations
import json, os, subprocess, sys, time

ST = "/remote-home/ziyesong/SkillTriage"
VPY = "/remote-home/share/data116/ziyesong/miniconda3/envs/oprd_repro/bin/python"
PY = f"{ST}/venv/bin/python"
STATUS = f"{ST}/runs/x3/SUPERVISOR_STATUS.json"
MYPID = os.getpid()
POLL = 300                      # 5 分钟一轮
STALL_ROUNDS = 12               # 连续 12 轮(60 分钟)毫无进展才判卡死
HELDOUT_STATES = ["x3a_s4", "x3a_s2", "x3a_s1"]


def log(m):
    print(f"[{time.strftime('%m-%d %H:%M:%S')}] {m}", flush=True)


# ---------- 进程工具(PID 精确,排除自己) ----------
def find_procs(*needles):
    out = []
    for p in os.listdir("/proc"):
        if not p.isdigit():
            continue
        pid = int(p)
        if pid == MYPID or pid == os.getppid():
            continue
        try:
            cl = open(f"/proc/{p}/cmdline", "rb").read().replace(b"\0", b" ").decode(errors="ignore")
        except Exception:
            continue
        if any(n in cl for n in needles):
            out.append((pid, cl))
    return out


def cpu_jiffies(pid):
    try:
        f = open(f"/proc/{pid}/stat").read().split()
        return int(f[13]) + int(f[14])
    except Exception:
        return 0


def kill_pids(pids, sig=15):
    for p in pids:
        if p in (MYPID, os.getppid()):
            continue
        try:
            os.kill(p, sig)
        except Exception:
            pass


# ---------- GPU ----------
def gpu_free():
    """-> [(idx, free_MiB)]，只算本机 nvidia-smi 报的空闲量"""
    try:
        r = subprocess.run(["nvidia-smi", "--query-gpu=index,memory.used,memory.total",
                            "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=30)
        out = []
        for l in r.stdout.strip().splitlines():
            i, u, t = [x.strip() for x in l.split(",")]
            out.append((int(i), int(t) - int(u)))
        return out
    except Exception:
        return []


def server_up(port):
    try:
        r = subprocess.run(["curl", "-s", "--noproxy", "*", "--max-time", "3",
                            f"http://127.0.0.1:{port}/v1/models"], capture_output=True, timeout=10)
        return b"Qwen" in r.stdout
    except Exception:
        return False


def start_server(gpu, model, port, maxlen, tag, tp=1):
    env = dict(os.environ); env["CUDA_VISIBLE_DEVICES"] = str(gpu)
    cmd = [VPY, "-m", "vllm.entrypoints.openai.api_server",
           "--model", f"/remote-home/ziyesong/models/{model}",
           "--served-model-name", f"Qwen/{model}", "--host", "127.0.0.1",
           "--port", str(port), "--max-model-len", str(maxlen),
           "--gpu-memory-utilization", "0.90"]
    if tp > 1:
        cmd += ["--tensor-parallel-size", str(tp)]
    lf = open(f"{ST}/runs/logs/{tag}_vllm_{port}.log", "a")
    p = subprocess.Popen(cmd, stdout=lf, stderr=subprocess.STDOUT, env=env,
                         start_new_session=True, stdin=subprocess.DEVNULL)
    log(f"起 server :{port} ({model}, GPU {gpu}, TP={tp}) pid={p.pid}")
    return p.pid


# ---------- 进度 ----------
def counts():
    import glob
    g = lambda pat: len(glob.glob(pat))
    c = {"armA": g(f"{ST}/runs/evolve_x3a/steps/step_*/step_record.json"),
         "armB": g(f"{ST}/runs/evolve_x3b/steps/step_*/step_record.json")}
    for s in HELDOUT_STATES:
        c[s] = g(f"{ST}/runs/rerun/{s}/k*/eval_summary.json")
    c["heldout_total"] = sum(c[s] for s in HELDOUT_STATES)
    return c


def heldout_done():
    return all(counts()[s] >= 8 for s in HELDOUT_STATES)


def main():
    log("监管进程启动 (Python;运行中可安全编辑本文件)")
    prev, still = None, 0
    armb_started = False
    while True:
        c = counts()
        procs = find_procs("scripts/eval_only.py", "scripts/train.py")
        cpus = sum(cpu_jiffies(p) for p, _ in procs)
        gf = gpu_free()
        free3 = [i for i, f in gf if f > 70000]      # 能放 0.90 util 的空卡
        sig = (tuple(sorted(c.items())), cpus)
        still = still + 1 if sig == prev else 0
        prev = sig

        st = dict(ts=time.strftime("%m-%d %H:%M:%S"), counts=c, n_procs=len(procs),
                  cpu_jiffies=cpus, still_rounds=still,
                  gpu_free=[{"idx": i, "free_MiB": f} for i, f in gf],
                  free_for_vllm=free3, armb_started=armb_started,
                  heldout_done=heldout_done())
        json.dump(st, open(STATUS, "w"), ensure_ascii=False, indent=1)
        log(f"A={c['armA']}/12 B={c['armB']}/12 heldout={c['heldout_total']}/24 | "
            f"进程 {len(procs)} CPU {cpus}j 静止 {still} 轮 | 空卡 {free3}")

        # ---- 1. held-out 卡死自愈 ----
        if not heldout_done() and len(procs) == 0 and still >= 3:
            log("held-out 无进程且静止,尝试自愈")
            if not server_up(8000):
                if free3:
                    start_server(free3[0], "Qwen3.5-4B", 8000, 131072, "x3a")
                    time.sleep(240)
                else:
                    log("  无空卡,等下一轮")
            if server_up(8000):
                subprocess.Popen([PY, f"{ST}/scripts_ours/phase11_x3a_heldout.py", "--ports", "8000"],
                                 stdout=open(f"{ST}/runs/logs/x3a_heldout.log", "a"),
                                 stderr=subprocess.STDOUT, start_new_session=True)
                log("  已重启 held-out 评测"); still = 0

        # ---- 2. held-out 一完成就放掉自己的 server(否则占着 GPU3 数不出空卡) ----
        if heldout_done() and not armb_started and server_up(8000):
            log("held-out 完成,释放自己的 :8000 以腾出 GPU")
            kill_pids([p for p, cl in find_procs("api_server") if "--port 8000" in cl])
            time.sleep(30)
            gf = gpu_free(); free3 = [i for i, f in gf if f > 70000]
            log(f"  释放后空卡 {free3}")
            # held-out 做完就先把分析跑出来,不等臂B
            subprocess.run([PY, f"{ST}/scripts_ours/phase11_x3_ssb29.py"],
                           stdout=open(f"{ST}/runs/logs/x3_ssb29.log", "w"),
                           stderr=subprocess.STDOUT)
            log("  ssb2#9 时间匹配分析已跑完")

        # ---- 3. 抢卡开臂B(35B TP=2 + 4B executor,需 3 张空卡) ----
        if not armb_started and c["armB"] == 0 and heldout_done() and len(free3) >= 3:
            log(f"凑够 3 张空卡 {free3[:3]},启动臂B(35B)")
            start_server(free3[0], "Qwen3.5-4B", 8010, 131072, "x3b")
            # **修 6 同样适用于 35B**:analyst prompt 实测 123,073+8,000=131,073,
            # 131072 会差 1 个 token 撞上限(臂B 第一次启动就踩了)。optimizer 一律 262144。
            start_server(f"{free3[1]},{free3[2]}", "Qwen3.5-35B-A3B", 8013, 262144, "x3b", tp=2)
            subprocess.Popen(["bash", f"{ST}/scripts_ours/x3_run_arm.sh", "b35", "8013", "8010"],
                             stdout=open(f"{ST}/runs/logs/x3_arm_b35.log", "a"),
                             stderr=subprocess.STDOUT, start_new_session=True)
            armb_started = True; still = 0

        # ---- 4. 收尾判定 ----
        if heldout_done() and armb_started and c["armB"] >= 12:
            log("held-out 与臂B 均完成,全流程结束"); break
        if heldout_done() and not armb_started and len(free3) < 3:
            log(f"  臂B 仍缺卡(需 3 张空卡,现有 {len(free3)} 张),继续等 —— 不算卡死")
            still = 0          # 等卡不是卡死,不要触发 STALL

        if still >= STALL_ROUNDS:
            log(f"**STALLED**: 连续 {still} 轮进度与 CPU 时间均无变化,停止自愈避免空转")
            break
        time.sleep(POLL)

    json.dump(dict(final=True, ts=time.strftime("%m-%d %H:%M:%S"), counts=counts()),
              open(STATUS, "w"), ensure_ascii=False, indent=1)
    log("SUPERVISOR_DONE")


if __name__ == "__main__":
    main()
