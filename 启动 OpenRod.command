#!/bin/bash
set -eu
cd -- "$(dirname -- "$0")"
if ! command -v python3 >/dev/null || ! python3 -c 'import sys; sys.exit(sys.version_info < (3, 10))'; then
  printf '需要 Python 3.10 或更新版本。安装后重新运行。\n'
  read -r -p '按回车关闭窗口。' _
  exit 1
fi
PY=python3
if [[ -x .venv/bin/python ]] && .venv/bin/python -c 'import numpy' 2>/dev/null; then
  PY=.venv/bin/python
elif ! python3 -c 'import numpy' 2>/dev/null; then
  printf '第一次启动需要在项目的 .venv 中安装 NumPy，不改系统 Python。\n'
  read -r -p '允许从 PyPI 下载并安装 NumPy 吗？[y/N] ' answer
  case "$answer" in y|Y|yes|YES) ;; *) exit 0;; esac
  python3 -m venv .venv
  .venv/bin/python -m pip install 'numpy>=1.24'
  PY=.venv/bin/python
fi
export PYTHONPATH="$PWD/src"
"$PY" - <<'PY'
from pathlib import Path
import sys, threading, webbrowser

sys.path.insert(0, str(Path("examples/design").resolve()))
import workbench

with workbench.local_server() as server:
    url = f"http://127.0.0.1:{server.server_port}"
    print(f"OpenRod 工作台：{url}（保持终端打开；Ctrl+C 停止）", flush=True)
    if server.server_port != workbench.FIXED_PORT:
        print("注意：常用端口被占用（可能已经开着一个工作台），这次换了临时端口。外观搭配里之前保存的搭配和上传的零件在这个窗口里看不到。", flush=True)
    threading.Thread(target=webbrowser.open, args=(url,), daemon=True).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
PY
