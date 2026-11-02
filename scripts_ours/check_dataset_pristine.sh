#!/bin/bash
# 数据集完整性探测器:任何 SSB 采集跑完后必须调用。与 pristine tar 逐字节对账,有差异即报错退出。
# 2026-09-24 加。背景:executor 曾两次改写共享输入(共 13 个 _init.xlsx),chmod/chattr 都拦不住 root。
ST=/remote-home/ziyesong/SkillTriage
DR=$ST/downloads/datasets/SpreadsheetBench/spreadsheetbench_verified_400
T=$ST/downloads/datasets/SpreadsheetBench/spreadsheetbench_verified_400.tar.gz
P=${TMPDIR:-/tmp}/ssb_pristine_check.$$; mkdir -p $P; tar xzf $T -C $P 2>/dev/null
R=$P/spreadsheetbench_verified_400
$ST/venv/bin/python - "$DR" "$R" <<'PY'
import sys,os,hashlib,glob
DR,R=sys.argv[1],sys.argv[2]
m=lambda p: hashlib.md5(open(p,'rb').read()).hexdigest()
tf=[f for f in glob.glob(f"{R}/**/*",recursive=True) if os.path.isfile(f)]
bad=[os.path.relpath(f,R) for f in tf if not os.path.exists(f"{DR}/{os.path.relpath(f,R)}") or m(f)!=m(f"{DR}/{os.path.relpath(f,R)}")]
ex=[os.path.relpath(f,DR) for f in glob.glob(f"{DR}/**/*",recursive=True) if os.path.isfile(f) and not os.path.exists(f"{R}/{os.path.relpath(f,DR)}")]
if bad or ex:
    print(f"**DATASET_CORRUPTED** 不一致 {len(bad)} 个 {bad[:6]} / 多出 {len(ex)} 个 {ex[:6]}"); sys.exit(2)
print(f"DATASET_PRISTINE_OK ({len(tf)} 个文件逐字节一致)")
PY
rc=$?; rm -rf $P; exit $rc
