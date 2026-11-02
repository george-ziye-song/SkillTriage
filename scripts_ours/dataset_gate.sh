#!/bin/bash
# 开跑前的门(Phase 13 §2.2):数据集全量与 pristine tar 逐字节对账,不一致就拒绝启动(exit 2)。
# 用法:在任何 SSB 采集脚本最前面 `bash scripts_ours/dataset_gate.sh || exit 2`
out=$(bash /remote-home/ziyesong/SkillTriage/scripts_ours/check_dataset_pristine.sh 2>&1); rc=$?
echo "[dataset_gate $(date '+%m-%d %H:%M:%S')] $out"
if [ $rc -ne 0 ]; then echo "[dataset_gate] **拒绝启动**:数据集不是 pristine。先 restore 再跑。"; exit 2; fi
exit 0
