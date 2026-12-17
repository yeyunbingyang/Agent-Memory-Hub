"""从项目目录启动面板，并与技能命令共用本机端口选择。"""

import http.client
import json
import os
import socket
from pathlib import Path

from amh.paths import frontend_dist_dir, workspace_root

HOST = "127.0.0.1"
ROOT = workspace_root(__file__)


def candidate_ports():
    if "AMH_PORT" not in os.environ:
        return (8765, 8766)
    try:
        port = int(os.environ["AMH_PORT"])
        if 1 <= port <= 65535:
            return (port,)
    except ValueError:
        pass
    raise RuntimeError("AMH_PORT 必须为 1 到 65535 之间的整数。")


def probe(port):
    """只读核对 Hub 的扫描状态摘要，不向其他应用发送技能命令。"""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.bind((HOST, port))
            return "free"
    except OSError:
        pass
    conn = http.client.HTTPConnection(HOST, port, timeout=1.5)
    try:
        conn.request("GET", "/api/discovery/status?summary=true")
        response = conn.getresponse()
        if response.status == 200 and response.headers.get_content_type() == "application/json":
            data = json.loads(response.read(1024))
            if isinstance(data, dict) and set(data) == {"finished_at"}:
                return "hub"
    except ConnectionRefusedError:
        return "free"
    except (OSError, ValueError, http.client.HTTPException):
        pass
    finally:
        conn.close()
    return "busy"


def locate():
    """即使首选端口已经释放，也优先复用另一个端口上的现有面板。"""
    available = None
    for port in candidate_ports():
        state = probe(port)
        if state == "hub":
            return port, True
        if state == "free" and available is None:
            available = port
    return available, False


def start(no_browser=False, no_scan=False):
    port, running = locate()
    if port is None:
        raise RuntimeError("面板端口已被占用。请设置 AMH_PORT 指定其他端口，原服务未被改动。")
    url = f"http://{HOST}:{port}/"

    def show():
        print(f"Agent Hub  {url}", flush=True)
        if not no_browser:
            import webbrowser
            try:
                if not webbrowser.open(url):
                    print("请在浏览器中打开上方地址。")
            except (OSError, webbrowser.Error):
                print("请在浏览器中打开上方地址。")

    if running:
        print("已复用正在运行的 Agent Hub，保留该实例的扫描设置。")
        show()
        return 0
    if not (frontend_dist_dir(ROOT) / "index.html").is_file():
        raise RuntimeError("缺少前端文件，请先在项目根目录执行 npm.cmd --prefix app/frontend run build。")

    import uvicorn
    from amh.app import create_app

    class HubServer(uvicorn.Server):
        async def startup(self, sockets=None):
            await super().startup(sockets)
            if self.started:
                print("保留此窗口，按 Ctrl+C 停止服务。")
                show()

    if no_scan:
        print("本次不启动自动扫描和纠偏。手动管理功能仍可写入。")
    server_box = {}
    app = create_app(shutdown_handler=lambda: setattr(server_box["server"], "should_exit", True) if "server" in server_box else None)
    server = HubServer(uvicorn.Config(app, host=HOST, port=port, lifespan="off" if no_scan else "on"))
    server_box["server"] = server
    try:
        server.run()
    except KeyboardInterrupt:
        return 0
    return 0 if server.started else 1
