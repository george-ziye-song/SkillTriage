#!/bin/bash
# Phase 17 §3.3 SearchQA 原版 gate 臂:x17_run_sq_orig.sh <arm: a|b12> <seed> <opt_port> <tgt_port> <out_dir>
# a = 原版 SkillOpt(k=1、参照缓存、edit_budget 4);b12 = 原版 gate + edit_budget 12(optimizer.learning_rate=12)。9B optimizer,代码 runs/repo_sandbox(未打 v2 补丁)。
ST=/remote-home/ziyesong/SkillTriage; ARM=$1; shift
case $ARM in a) export EXTRA="";; b12) export EXTRA="optimizer.learning_rate=12";; *) echo "未知 arm $ARM"; exit 2;; esac
exec bash $ST/scripts_ours/x16_run_sq_arm.sh 9b "$@"
