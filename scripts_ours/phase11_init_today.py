#!/usr/bin/env python3
"""补一个**与臂B 同日**的新鲜 init 基线(tag = x3_init_d24)。

为什么必须补:臂B 的 held-out 相对 `x3_init` 是 **+4.27pp(p<0.0001)**,是全项目
第一个 SSB 正向结果;但 `x3_init` 采于 09-22、臂B 采于 09-24,**隔了 2 天**,
而 Phase 10/11 已证明时间间隔会造假信号。同日基线是这条结论能不能写的前提。

skill 用 `runs/evolve_x3b/skills/skill_init_copy.md`(与 initial.md 逐字节相同),
因为 runner 会把文件名拼到该目录下。
"""
import sys
sys.path.insert(0,"/remote-home/ziyesong/SkillTriage/scripts_ours")
import phase11_x3b_heldout as H
H.STATES=[("x3_init_d24","skill_init_copy.md")]
if __name__=="__main__":
    sys.argv=["x","--ports","8010,8016,8017","--kmax","8"]
    H.main()
