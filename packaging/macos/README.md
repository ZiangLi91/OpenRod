# OpenRod for Mac

这份开发版使用 Apple 芯片 Mac、Homebrew Python 3.15、NumPy 2.5.5 和 PyInstaller 6.22.3 构建。仅在本机 macOS 26.6.2 测试。应用使用本机浏览器，计算服务只监听 127.0.0.1。首次打开会启动默认浏览器。退出工作台前请保存设计 JSON，关闭浏览器标签页不会停止服务。

应用使用本地临时签名，未经过 Apple 公证。构建脚本按此开发机的依赖版本收集许可文件，其他环境需核对路径和版本。使用新的输出目录构建，避免覆盖已有版本。

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install numpy==2.5.5 pyinstaller==6.22.3
bash packaging/macos/build.sh
```

本机验收时，在装有 Playwright 和 Chromium 的测试环境中运行以下命令。该入口不弹出启动对话框。

```sh
OPENROD_BINARY="$PWD/dist/release/OpenRod.app/Contents/MacOS/OpenRod" python tests/browser_workbench.py
```
