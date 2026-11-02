#!/usr/bin/env python3
"""phase13:x5p 已完成(8/8),续跑 x4p 四格 + 消融四格剩余的 (格,k),N 张卡各起一个 4B server 并行。
复用 phase13_run_pandas 的 gate/server/run_one/worker(已完成的 k 目录自动 skip)。跑完把用过的卡重新用 holder 占住(留给 §五)。
用法:phase13_run_x4p_resume.py --gpus 3 6 0 2 7
"""
import argparse, json, os, queue, subprocess, sys, threading, time
sys.path.insert(0, "/remote-home/ziyesong/SkillTriage/scripts_ours")
import phase13_run_pandas as R
ST = R.ST
def rehold(gpu):
    p = subprocess.Popen([R.VPY, f"{ST}/scripts_ours/gpu_holder.py", str(gpu), "70"], stdout=open(f"{ST}/runs/gpu_grab/holder_{gpu}.log", "a"), stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, start_new_session=True)
    open(f"{ST}/runs/gpu_grab/held_{gpu}.pid", "w").write(str(p.pid)); R.log(f"GPU{gpu} 重新占住 holder pid={p.pid}")
def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--gpus", nargs="+", type=int, required=True); ap.add_argument("--kmax", type=int, default=8); a = ap.parse_args()
    man = json.load(open(f"{ST}/runs/x13/manifest.json"))
    if not R.gate("续跑前"): sys.exit(2)
    for g in a.gpus: subprocess.run(["bash", f"{ST}/scripts_ours/gpu_release.sh", str(g)])
    time.sleep(5)
    servers = {}
    for i, g in enumerate(a.gpus):
        port = 8010 + i; servers[port] = (g, R.start_server(g, port, "Qwen/Qwen3.5-4B"))
    q = queue.Queue()
    for k in range(1, a.kmax + 1):
        for t in R.X4: q.put((k, t))
    R.log(f"队列 x4p+消融 {q.qsize()} 个 (格,k)(已完成的会 skip);{len(servers)} 个 4B worker")
    def side(port):
        if not R.wait_server(port): R.log(f":{port} 起服超时"); R.STOP.set(); return
        R.worker(port, q, man, f"4B@{port}")
    ths = [threading.Thread(target=side, args=(p,), daemon=True) for p in servers]
    for t in ths: t.start()
    for t in ths: t.join()
    for port, (g, p) in servers.items(): R.stop_server(p, port)
    for g in a.gpus: rehold(g)
    done = [(c, k, s) for c, k, s in R.DONE if s != "skip"]
    json.dump([{"cell": c, "k": k, "status": s} for c, k, s in R.DONE], open(f"{ST}/runs/x13/collect_log_resume.json", "w"), ensure_ascii=False, indent=1)
    R.gate("全部跑完")
    R.log(f"本次实际跑 {len(done)} 个,ok {sum(1 for _,_,s in done if s.startswith('ok'))};STOP={R.STOP.is_set()}")
    R.log("X13_STOPPED" if R.STOP.is_set() else "X13_COLLECT_DONE")
if __name__ == "__main__": main()
