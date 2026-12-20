"""Mac launcher. The local service lives only while the launcher is running."""

import subprocess
import sys
import threading

import workbench


def main():
    if "--port" in sys.argv:
        workbench.main()
        return
    with workbench.HTTPServer(("127.0.0.1", 0), workbench.Handler) as server:
        url = f"http://127.0.0.1:{server.server_port}"
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            while True:
                subprocess.run(["/usr/bin/open", url], check=False)
                script = (
                    'button returned of (display dialog "工作台正在本机运行。\\n'
                    + url + '\\n\\n退出前请在浏览器中保存设计。" '
                    'with title "OpenRod" buttons {"退出工作台", "重新打开"} '
                    'default button "重新打开")'
                )
                answer = subprocess.run(["/usr/bin/osascript", "-e", script],
                                        capture_output=True, text=True)
                if answer.stdout.strip() != "重新打开":
                    break
        finally:
            server.shutdown()
            worker.join()


if __name__ == "__main__":
    main()
