#!/usr/bin/env python3
"""占住一张 GPU:分配 <GB> 显存后一直睡,直到被 kill。用法:gpu_holder.py <物理gpu号> <GB>
用 oprd_repro 的 python(venv 没 torch)。分配失败(被人抢先)→ 退出码 3,让 grab 循环下次再试。"""
import os, sys, time, signal
gpu, gb = sys.argv[1], float(sys.argv[2])
os.environ["CUDA_VISIBLE_DEVICES"] = gpu
import torch
try:
    blk = torch.empty(int(gb * 1024**3), dtype=torch.uint8, device="cuda:0")
    blk.fill_(0)   # 真正触碰显存
except Exception as e:
    print(f"GPU{gpu}: 分配 {gb}GB 失败: {e}", flush=True); sys.exit(3)
print(f"GPU{gpu}: 已占 {gb}GB, pid={os.getpid()}", flush=True)
signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
while True: time.sleep(60)
