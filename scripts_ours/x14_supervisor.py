#!/usr/bin/env python3
"""Phase 14 进化链 supervisor(Python:整文件加载,运行中可安全编辑源文件)。
用法:x14_supervisor.py --rounds r1 r2
每轮里的链并行跑;链 = 独占 4B executor server + optimizer server(9B 单卡 / 35B TP=2 双卡)。
判活:out_dir 下最新文件 mtime(每题落盘就是心跳)+ train.py 是否存活;不用日志 mtime。
自愈:arm 进程没写 DONE 就退出 → 重启(trainer 从 runtime_state.json 续跑),最多 3 次;2.5h 无新文件 → 视为卡死,杀 train 重启。
每条链跑完:停 server(精确 pid)、写 <name>.DONE、出 chain report、把卡重新 holder 占住。
"""
from __future__ import annotations
import argparse, glob, json, os, subprocess, sys, time
ST = "/remote-home/ziyesong/SkillTriage"; VPY = "/remote-home/share/data116/ziyesong/miniconda3/envs/oprd_repro/bin/python"
X14 = f"{ST}/runs/x14"; LOGD = f"{ST}/runs/logs"; GD = f"{ST}/runs/gpu_grab"
os.makedirs(X14, exist_ok=True)
CHAINS = {
    "A2": dict(arm="a9",  seed=44, exec_gpu=2, opt_gpus=[0],    exec_port=8100, opt_port=8101, opt_model="Qwen3.5-9B",      opt_maxlen=262144),
    "B2": dict(arm="b35", seed=44, exec_gpu=3, opt_gpus=[6, 7], exec_port=8102, opt_port=8103, opt_model="Qwen3.5-35B-A3B", opt_maxlen=262144),
    "A3": dict(arm="a9",  seed=45, exec_gpu=2, opt_gpus=[0],    exec_port=8100, opt_port=8101, opt_model="Qwen3.5-9B",      opt_maxlen=262144),
    "B3": dict(arm="b35", seed=45, exec_gpu=3, opt_gpus=[6, 7], exec_port=8102, opt_port=8103, opt_model="Qwen3.5-35B-A3B", opt_maxlen=262144),
    "Bseg43": dict(arm="bseg", seed=43, exec_gpu=3, opt_gpus=[6, 7], exec_port=8102, opt_port=8103, opt_model="Qwen3.5-35B-A3B", opt_maxlen=262144),
    "Bseg44": dict(arm="bseg", seed=44, exec_gpu=3, opt_gpus=[6, 7], exec_port=8102, opt_port=8103, opt_model="Qwen3.5-35B-A3B", opt_maxlen=262144),
    "Bseg45": dict(arm="bseg", seed=45, exec_gpu=3, opt_gpus=[6, 7], exec_port=8102, opt_port=8103, opt_model="Qwen3.5-35B-A3B", opt_maxlen=262144),
    "A1p": dict(arm="a9",  seed=43, exec_gpu=3, opt_gpus=[6],    exec_port=8102, opt_port=8103, opt_model="Qwen3.5-9B",      opt_maxlen=262144),   # 09-27 起只用 3/6/7 三张卡
    "B1p": dict(arm="b35", seed=43, exec_gpu=3, opt_gpus=[6, 7], exec_port=8102, opt_port=8103, opt_model="Qwen3.5-35B-A3B", opt_maxlen=262144),
    # ── Phase 16(10-09 起,卡 = 2/3/7:exec GPU3,35B TP2 @ GPU2+7;脚本 x16_run_arm.sh)──
    "Bseg44v2": dict(arm="bseg", seed=44, exec_gpu=3, opt_gpus=[2, 7], exec_port=8102, opt_port=8103, opt_model="Qwen3.5-35B-A3B", opt_maxlen=262144, script="x16_run_arm.sh"),
    "Bseg45v2": dict(arm="bseg", seed=45, exec_gpu=3, opt_gpus=[2, 7], exec_port=8102, opt_port=8103, opt_model="Qwen3.5-35B-A3B", opt_maxlen=262144, script="x16_run_arm.sh"),
    "B12":      dict(arm="b12",  seed=44, exec_gpu=3, opt_gpus=[2, 7], exec_port=8102, opt_port=8103, opt_model="Qwen3.5-35B-A3B", opt_maxlen=262144, script="x16_run_arm.sh"),
    # ── Phase 16 SearchQA 复制场地(§一.4 过线):9B @GPU2 + 4B @GPU3,seed × {bseg, bstep} ──
    **{f"SQ{arm}{sd}": dict(arm=arm, seed=sd, exec_gpu=3, opt_gpus=[2], exec_port=8102, opt_port=8101, opt_model="Qwen3.5-9B", opt_maxlen=262144, script="x16_run_sq_arm2.sh")
       for sd in (43, 44, 45) for arm in ("bseg", "bstep")},
    # Phase 17 §3.3:SearchQA 原版臂补齐 + edit_budget=12 对照臂(原版 gate,9B);SSB 干净 B12(与 B 臂同:k=1 参照缓存,35B TP2)
    **{f"SQ_A{sd}": dict(arm="a", seed=sd, exec_gpu=3, opt_gpus=[2], exec_port=8102, opt_port=8101, opt_model="Qwen3.5-9B", opt_maxlen=262144, script="x17_run_sq_orig.sh") for sd in (44, 45)},
    **{f"SQb12_{sd}": dict(arm="b12", seed=sd, exec_gpu=3, opt_gpus=[2], exec_port=8102, opt_port=8101, opt_model="Qwen3.5-9B", opt_maxlen=262144, script="x17_run_sq_orig.sh") for sd in (43, 44, 45)},
    "B12c": dict(arm="b12clean", seed=44, exec_gpu=int(os.environ.get("B12C_EXEC_GPU", "5")), opt_gpus=[int(g) for g in os.environ.get("B12C_OPT_GPUS", "2,3").split(",")], exec_port=8102, opt_port=8103, opt_model="Qwen3.5-35B-A3B", opt_maxlen=262144, script="x16_run_arm.sh"),
    # 10-19:验证集每题 32 次采样(gate k=32 两侧新鲜;E3 v3 其余同);35B 在 K32_OPT_GPUS(默认 0,7)@8104,4B 在 K32_EXEC_GPU(默认 5)
    **{f"E3_bstep_k32{sd}": dict(arm="ssb_bstep_k32", seed=sd, exec_gpu=int(os.environ.get("K32_EXEC_GPU", "5")), opt_gpus=[int(g) for g in os.environ.get("K32_OPT_GPUS", "0,7").split(",")], exec_port=8141 + i, opt_port=8104, opt_model="Qwen3.5-35B-A3B", opt_maxlen=262144, script="x17_run_arm_v3.sh") for i, sd in enumerate((44, 45, 43))},
    # 10-17:原版-无 slow update 基线(与 E3 同条件),共享 35B@8103;4B 在 GPU 1 / 7(可用 BNS_GPUS 覆盖)
    **{f"Bns{sd}": dict(arm="b_noslow", seed=sd, exec_gpu=int(os.environ.get("BNS_GPUS", "1,7,5").split(",")[i]), opt_gpus=[int(g) for g in os.environ.get("E3_OPT_GPUS", "2,3").split(",")], exec_port=8130 + i, opt_port=8103, opt_model="Qwen3.5-35B-A3B", opt_maxlen=262144, script="x16_run_arm.sh") for i, sd in enumerate((44, 45, 43))},
    # Phase 17 v3(记忆 + racing):烟测 + SearchQA 段式/逐步 × 3 seed(9B)
    "SMOKEv3": dict(arm="smoke", seed=43, exec_gpu=3, opt_gpus=[2], exec_port=8102, opt_port=8101, opt_model="Qwen3.5-9B", opt_maxlen=262144, script="x17_run_arm_v3.sh"),
    **{f"SQ3{arm}{sd}": dict(arm=f"sq_{arm}3", seed=sd, exec_gpu=3, opt_gpus=[2], exec_port=8102, opt_port=8101, opt_model="Qwen3.5-9B", opt_maxlen=262144, script="x17_run_arm_v3.sh") for sd in (43, 44, 45) for arm in ("bseg", "bstep")},
    # E3(reply 10-15):SSB 等预算 攒 vs 加 k,三臂同记忆 v3、不开 slow update;共享一台 35B TP2(E3_OPT_GPUS,默认 2,3);4B 每链一张:
    #   轮 e3a/e3b/e3c = {bseg3, bstep_k2} × seed 44/45/43 用 GPU 5/7;轮 e3k4 = bstep_k4 × 三 seed 用 GPU 5/7/1(E4 用完 GPU 1 之后)
    **{f"E3_{arm}{sd}": dict(arm=f"ssb_{arm}", seed=sd, exec_gpu={"bseg3": 5, "bstep_k2": 7, "bstep_k4": {44: 5, 45: 7, 43: 1}[sd]}[arm], opt_gpus=[int(g) for g in os.environ.get("E3_OPT_GPUS", "2,3").split(",")],
                             exec_port=8120 + {44: 0, 45: 3, 43: 6}[sd] + i, opt_port=8103, opt_model="Qwen3.5-35B-A3B", opt_maxlen=262144, script="x17_run_arm_v3.sh")
       for sd in (44, 45, 43) for i, arm in enumerate(("bseg3", "bstep_k2", "bstep_k4"))},

}
# r3 起:seg 链占 3/6/7,A1'(9B)同时用 0/2 —— 5 张卡不空转;B1' 最后单独(3 张)
ROUNDS = {"r1": ["A2", "B2"], "r2": ["A3", "B3"], "r3": ["Bseg43"], "r4": ["Bseg44"], "r5": ["Bseg45"], "r6": ["B1p"], "r7": ["A1p"],
          "p16a": ["Bseg44v2"], "p16b": ["Bseg45v2"], "p16c": ["B12"],
          **{f"p16sq{sd}{arm}": [f"SQ{arm}{sd}"] for sd in (43, 44, 45) for arm in ("bseg", "bstep")},   # Phase 16:SSB 三轮 + SearchQA 六轮,全部串行
          "p17sqA44": ["SQ_A44"], "p17sqA45": ["SQ_A45"], "p17sqb12_43": ["SQb12_43"], "p17sqb12_44": ["SQb12_44"], "p17sqb12_45": ["SQb12_45"], "p17b12c": ["B12c"],
          "p17smoke": ["SMOKEv3"], **{f"p17sq3{sd}{arm}": [f"SQ3{arm}{sd}"] for sd in (43, 44, 45) for arm in ("bseg", "bstep")},
          **{f"e3s{sd}": [f"E3_bseg3{sd}", f"E3_bstep_k2{sd}", f"E3_bstep_k4{sd}"] for sd in (44, 45, 43)},
          "e3a": ["E3_bseg344", "E3_bstep_k244"], "e3b": ["E3_bseg345", "E3_bstep_k245"], "e3c": ["E3_bseg343", "E3_bstep_k243"], "e3k4": ["E3_bstep_k444", "E3_bstep_k445", "E3_bstep_k443"], "bns": ["Bns44", "Bns45"], "bns43": ["Bns43"], **{f"e3k32_{sd}": [f"E3_bstep_k32{sd}"] for sd in (44, 45, 43)}}   # Phase 17 §3.3 + v3 + E3(三链一轮,共享 35B)
POLL = 300; STALL_S = 2.5 * 3600; MAX_RESTART = 3
def log(m):
    line = f"[{time.strftime('%m-%d %H:%M:%S')}] {m}"; print(line, flush=True)
    with open(f"{X14}/supervisor.log", "a") as f: f.write(line + "\n")
def find_procs(*needles):
    out = []
    for p in os.listdir("/proc"):
        if not p.isdigit() or int(p) == os.getpid(): continue
        try: cl = open(f"/proc/{p}/cmdline", "rb").read().replace(b"\0", b" ").decode(errors="ignore")
        except Exception: continue
        if cl.startswith("/bin/bash -c ") or cl.startswith("bash -c "): continue   # 跳过 harness 包装 shell(cmdline 含命令原文,会误匹配)
        try: pass
        except Exception: continue
        if all(n in cl for n in needles): out.append((int(p), cl))
    return out
def alive(pid):
    try: os.kill(pid, 0); return True
    except Exception: return False
def kill(pids, sig=15):
    for p in pids:
        try: os.kill(p, sig)
        except Exception: pass
def server_up(port):
    r = subprocess.run(["curl", "-s", "--noproxy", "*", "--max-time", "3", f"http://127.0.0.1:{port}/v1/models"], capture_output=True)
    return r.returncode == 0 and b"Qwen" in r.stdout
def start_server(gpus, model, port, maxlen, tag):
    env = dict(os.environ, CUDA_VISIBLE_DEVICES=",".join(map(str, gpus))); env.pop("http_proxy", None); env.pop("https_proxy", None)
    cmd = [VPY, "-m", "vllm.entrypoints.openai.api_server", "--model", f"/remote-home/ziyesong/models/{model}", "--served-model-name", f"Qwen/{model}",
           "--host", "127.0.0.1", "--port", str(port), "--max-model-len", str(maxlen), "--gpu-memory-utilization", "0.90"]
    if len(gpus) > 1: cmd += ["--tensor-parallel-size", str(len(gpus))]
    if os.environ.get("PREFIX_FLAG"): cmd += [os.environ["PREFIX_FLAG"]]   # Phase 17:整批臂统一开/关 prefix caching(默认关,与已跑的批一致)
    p = subprocess.Popen(cmd, stdout=open(f"{LOGD}/{tag}_vllm_{port}.log", "a"), stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, env=env, start_new_session=True)
    log(f"起 server :{port} {model} GPU{gpus} tp={len(gpus)} pid={p.pid}"); return p.pid
def stop_port(port):
    pids = [p for p, cl in find_procs("api_server", f"--port {port}")]
    kill(pids, 15); time.sleep(20)
    left = [p for p in pids if alive(p)]; kill(left, 9)
    if pids: log(f"停 :{port} pids={pids}")
def release(gpus):
    for g in gpus: subprocess.run(["bash", f"{ST}/scripts_ours/gpu_release.sh", str(g)], capture_output=True)
def rehold(gpus):
    for g in gpus:
        p = subprocess.Popen([VPY, f"{ST}/scripts_ours/gpu_holder.py", str(g), "70"], stdout=open(f"{GD}/holder_{g}.log", "a"), stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, start_new_session=True)
        open(f"{GD}/held_{g}.pid", "w").write(str(p.pid))
    log(f"GPU{gpus} 重新 holder 占住")
def newest_mtime(d):
    m = 0
    for root, _, files in os.walk(d):
        for f in files:
            try: m = max(m, os.path.getmtime(os.path.join(root, f)))
            except Exception: pass
    return m
class Chain:
    def __init__(self, name):
        self.name = name; self.c = CHAINS[name]; self.out = f"{X14}/evolve_{name}"; self.log = f"{LOGD}/x14_{name}.log"
        self.restarts = 0; self.done = False; self.failed = False; self.arm_pid = None; self.last_progress = time.time()
    def gpus(self): return [self.c["exec_gpu"]] + self.c["opt_gpus"]
    def steps(self): return len(glob.glob(f"{self.out}/steps/step_*/step_record.json"))
    def total_steps(self):
        sc = str(self.c.get("script", "")); arm = str(self.c.get("arm", ""))
        return 4 if arm == "smoke" else 40 if ("sq" in sc or arm.startswith("sq_") or arm in ("a", "b12")) else 12
    def is_done(self): return os.path.exists(self.log) and any(m in open(self.log, errors="ignore").read() for m in ("X14_ARM_DONE", "X16_ARM_DONE", "X16_SQ_ARM_DONE", "X17_ARM_DONE"))
    def start_servers(self):
        c = self.c
        def starting(port): return bool(find_procs("api_server", f"--port {port}"))   # 已有进程在起(还没 up)就不要再起第二台(共享 35B 时同轮第二条链会撞上)
        if not server_up(c["exec_port"]) and not starting(c["exec_port"]): start_server([c["exec_gpu"]], "Qwen3.5-4B", c["exec_port"], 131072, f"x14_{self.name}")
        if not server_up(c["opt_port"]) and not starting(c["opt_port"]): start_server(c["opt_gpus"], c["opt_model"], c["opt_port"], c["opt_maxlen"], f"x14_{self.name}")
    def start_arm(self):
        c = self.c
        env = dict(os.environ, SEG_T=str(c.get("seg_T", 0)))   # Phase 16 §一.2 回放:早停 T=8 一次未触发 → 默认关(0)
        p = subprocess.Popen(["bash", f"{ST}/scripts_ours/{c.get('script', 'x14_run_arm.sh')}", c["arm"], str(c["seed"]), str(c["opt_port"]), str(c["exec_port"]), self.out],
                             stdout=open(self.log, "a"), stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, start_new_session=True, env=env)
        self.arm_pid = p.pid; self.last_progress = time.time(); log(f"{self.name}: 起 arm pid={p.pid}(第 {self.restarts} 次重启)")
    def train_pids(self): return [p for p, cl in find_procs("train.py", f"env.out_root={self.out}")]
    def launch(self):
        release(self.gpus()); time.sleep(5); self.start_servers(); self.start_arm()
    def check(self):
        if self.done or self.failed: return
        if self.is_done():
            self.done = True; log(f"{self.name}: DONE({self.steps()} 步)"); self.finish(); return
        st = self.steps(); nm = newest_mtime(self.out) if os.path.isdir(self.out) else 0
        if nm > self.last_progress: self.last_progress = nm
        arm_alive = self.arm_pid is not None and alive(self.arm_pid)
        srv = (server_up(self.c["exec_port"]), server_up(self.c["opt_port"]))
        log(f"{self.name}: 步 {st}/{self.total_steps()} | arm {'活' if arm_alive else '死'} | server exec/opt {srv} | 距上次产出 {(time.time()-self.last_progress)/60:.0f} min")
        stalled = time.time() - self.last_progress > STALL_S
        if not arm_alive or stalled:
            if self.restarts >= MAX_RESTART: self.failed = True; log(f"{self.name}: **FAILED**(重启 {self.restarts} 次后仍不行)"); open(f"{X14}/{self.name}.FAILED", "w").write(time.strftime("%m-%d %H:%M")); self.finish(False); return
            self.restarts += 1; log(f"{self.name}: {'卡死 '+str(int((time.time()-self.last_progress)/60))+' min' if stalled else 'arm 退出且未 DONE'} → 重启 #{self.restarts}")
            kill(self.train_pids(), 9)
            if self.arm_pid: kill([self.arm_pid], 9)
            time.sleep(5)
            if not all(srv):
                stop_port(self.c["exec_port"])
                if not self.opt_shared_alive(): stop_port(self.c["opt_port"])
                self.start_servers()
            self.start_arm()
    def opt_shared_alive(self):
        return any((o is not self) and (not o.done) and (not o.failed) and o.c["opt_port"] == self.c["opt_port"] for o in ACTIVE)
    def finish(self, ok=True):
        stop_port(self.c["exec_port"])
        if self.opt_shared_alive(): log(f"{self.name}: opt server :{self.c['opt_port']} 仍被其它链共用,不停")
        else: stop_port(self.c["opt_port"])
        subprocess.run([f"{ST}/venv/bin/python", f"{ST}/scripts_ours/x14_chain_report.py", self.out], stdout=open(f"{X14}/{self.name}.report.txt", "w"), stderr=subprocess.STDOUT)
        open(f"{X14}/{self.name}.DONE" if ok else f"{X14}/{self.name}.FAILED", "a").write(time.strftime("%m-%d %H:%M") + "\n")
        # 用户 09-26:用不到的卡不占着 —— 链结束不再 rehold;下一轮要用时直接起 server
ACTIVE: list = []   # 本轮的链(共享 server 判断用)
def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--rounds", nargs="+", required=True); a = ap.parse_args()
    open(f"{X14}/supervisor.pid", "w").write(str(os.getpid()))
    for rnd in a.rounds:
        names = ROUNDS[rnd]; chains = [Chain(n) for n in names]; ACTIVE[:] = chains
        log(f"===== 轮 {rnd}: {names} =====")
        r = subprocess.run(["bash", f"{ST}/scripts_ours/dataset_gate.sh"], capture_output=True, text=True)
        if r.returncode != 0: log(f"**数据集门未过,停止**:{r.stdout[-200:]}"); open(f"{X14}/SUPERVISOR_STOP", "w").write("dataset gate"); sys.exit(2)
        for ch in chains:
            if os.path.exists(f"{X14}/{ch.name}.DONE"): ch.done = True; log(f"{ch.name}: 已有 DONE,跳过"); continue
            ch.launch(); time.sleep(30)
        while not all(ch.done or ch.failed for ch in chains):
            time.sleep(POLL)
            for ch in chains: ch.check()
            json.dump({ch.name: dict(steps=ch.steps(), done=ch.done, failed=ch.failed, restarts=ch.restarts) for ch in chains} | {"round": rnd, "time": time.strftime("%m-%d %H:%M")}, open(f"{X14}/STATUS.json", "w"), indent=1)
        log(f"===== 轮 {rnd} 结束:{[(ch.name, 'DONE' if ch.done else 'FAILED') for ch in chains]} =====")
        open(f"{X14}/ROUND_{rnd}_DONE", "w").write(time.strftime("%m-%d %H:%M"))
        if any(ch.failed for ch in chains): log("有链 FAILED,停止后续轮"); open(f"{X14}/SUPERVISOR_STOP", "w").write("chain failed"); sys.exit(3)
    log("X14_SUPERVISOR_DONE")
if __name__ == "__main__": main()
