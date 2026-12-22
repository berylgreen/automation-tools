import argparse
import errno
import json
import mimetypes
import os
import subprocess
import threading
import time
import urllib.parse
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import collectFile


BASE_DIR = Path(__file__).resolve().parent
CONFIG_PATH = BASE_DIR / "config.ini"
WEB_DIR = BASE_DIR / "web"


class AppState:
    def __init__(self):
        self.lock = threading.Lock()
        self.scan_lock = threading.Lock()
        self.dialog_lock = threading.Lock()
        self.last_result = None
        self.last_error = ""
        self.scan_count = 0
        self.monitor_running = False
        self.monitor_interval = 10
        self.next_scan_at = None
        self.monitor_stop_event = threading.Event()
        self.monitor_thread = None
        self.monitor_notice = ""

    def get_config(self):
        return collectFile.load_config(CONFIG_PATH)

    def save_config(self, payload):
        current = self.get_config()
        merged = {
            "source_dir": payload.get("source_dir", current["source_dir"]),
            "student_id_list_file": payload.get("student_id_list_file", current["student_id_list_file"]),
            "output_dir_name": payload.get("output_dir_name", current["output_dir_name"]),
            "refresh_interval": int(payload.get("refresh_interval", current["refresh_interval"]) or 0),
            "student_id_prefix": payload.get("student_id_prefix", current["student_id_prefix"]),
            "target_extensions": payload.get("target_extensions", current["target_extensions"]),
            "required_extensions": payload.get("required_extensions", current["required_extensions"]),
        }
        saved = collectFile.save_config(CONFIG_PATH, merged)
        with self.lock:
            if saved["refresh_interval"] > 0:
                self.monitor_interval = saved["refresh_interval"]
        return saved

    def run_scan_once(self, config_override=None):
        with self.scan_lock:
            config_data = config_override if config_override is not None else self.get_config()
            try:
                result = collectFile.run_scan(config_data, BASE_DIR)
            except Exception as exc:
                with self.lock:
                    self.last_error = str(exc)
                raise
            with self.lock:
                self.last_result = result
                self.last_error = ""
                self.scan_count += 1
            return result

    def start_monitor(self, interval=None):
        config_data = self.get_config()
        effective_interval = interval if interval is not None else config_data.get("refresh_interval", 0)
        try:
            effective_interval = int(effective_interval)
        except (TypeError, ValueError):
            effective_interval = 10
        if effective_interval < 2:
            effective_interval = 10

        with self.lock:
            if self.monitor_running:
                self.monitor_interval = effective_interval
                return self.snapshot()
            self.monitor_running = True
            self.monitor_interval = effective_interval
            self.monitor_notice = ""
            self.monitor_stop_event = threading.Event()
            self.monitor_thread = threading.Thread(
                target=self._monitor_loop,
                args=(self.monitor_stop_event,),
                daemon=True,
            )
            self.monitor_thread.start()
        return self.snapshot()

    def stop_monitor(self, notice=""):
        with self.lock:
            self.monitor_running = False
            self.next_scan_at = None
            if notice:
                self.monitor_notice = notice
            self.monitor_stop_event.set()
        return self.snapshot()

    def _monitor_loop(self, stop_event):
        while not stop_event.is_set():
            try:
                result = self.run_scan_once()
                if result["missing_count"] == 0:
                    self.stop_monitor(notice="全员已提交，定时监控已自动结束。")
                    return
            except Exception:
                pass

            with self.lock:
                if not self.monitor_running:
                    return
                wait_seconds = max(2, self.monitor_interval)
                self.next_scan_at = time.time() + wait_seconds

            if stop_event.wait(wait_seconds):
                return

    def resolve_output_dir(self):
        with self.lock:
            if self.last_result and self.last_result.get("output_dir"):
                return Path(self.last_result["output_dir"])
        cfg = self.get_config()
        source_dir = collectFile.resolve_path(cfg["source_dir"], BASE_DIR)
        suffix = Path(cfg.get("output_dir_name") or "output").name or "output"
        return (source_dir.parent / f"{source_dir.name}_{suffix}").resolve()

    def resolve_allowed_roots(self):
        cfg = self.get_config()
        roots = [BASE_DIR.resolve()]
        if cfg.get("source_dir"):
            roots.append(collectFile.resolve_path(cfg["source_dir"], BASE_DIR).resolve())
        if cfg.get("student_id_list_file"):
            roots.append(collectFile.resolve_path(cfg["student_id_list_file"], BASE_DIR).resolve().parent)
        roots.append(self.resolve_output_dir())
        with self.lock:
            if self.last_result:
                for key in ("source_dir", "output_dir"):
                    if self.last_result.get(key):
                        roots.append(Path(self.last_result[key]).resolve())
                if self.last_result.get("roster_path"):
                    roots.append(Path(self.last_result["roster_path"]).resolve().parent)
        return roots

    def is_path_allowed(self, target):
        resolved = target.resolve()
        for root in self.resolve_allowed_roots():
            if resolved == root or root in resolved.parents:
                return True
        return False

    def snapshot(self):
        config_data = self.get_config()
        with self.lock:
            return {
                "config": config_data,
                "monitor": {
                    "running": self.monitor_running,
                    "interval": self.monitor_interval,
                    "next_scan_at": self.next_scan_at,
                    "scan_count": self.scan_count,
                    "last_error": self.last_error,
                    "notice": self.monitor_notice,
                },
                "result": self.last_result,
                "server_time": time.time(),
            }


STATE = AppState()


def pick_local_path(kind, initial=""):
    import tkinter as tk
    from tkinter import filedialog

    with STATE.dialog_lock:
        root = tk.Tk()
        root.withdraw()
        try:
            root.attributes("-topmost", True)
        except Exception:
            pass
        initial_dir = str(BASE_DIR)
        if initial:
            candidate = collectFile.resolve_path(initial, BASE_DIR)
            if candidate.is_dir():
                initial_dir = str(candidate)
            elif candidate.parent.is_dir():
                initial_dir = str(candidate.parent)
        try:
            if kind == "dir":
                selected = filedialog.askdirectory(
                    parent=root,
                    title="选择学生答卷收件目录",
                    initialdir=initial_dir,
                )
            else:
                selected = filedialog.askopenfilename(
                    parent=root,
                    title="选择学生名单文件",
                    initialdir=initial_dir,
                    filetypes=[
                        ("名单文件", "*.xlsx *.csv *.tsv *.txt"),
                        ("Excel 文件", "*.xlsx"),
                        ("文本/CSV 文件", "*.csv *.tsv *.txt"),
                        ("所有文件", "*.*"),
                    ],
                )
        finally:
            root.destroy()
        return selected or ""


class CollectHandler(BaseHTTPRequestHandler):
    server_version = "CollectFileConsole/1.0"

    def log_message(self, format, *args):
        return

    def _send_json(self, payload, status=HTTPStatus.OK):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _read_json_body(self):
        length = int(self.headers.get("Content-Length", "0") or "0")
        if length <= 0:
            return {}
        raw = self.rfile.read(length)
        return json.loads(raw.decode("utf-8"))

    def _serve_static(self, rel_path):
        clean = rel_path.lstrip("/") or "index.html"
        target = (WEB_DIR / clean).resolve()
        if WEB_DIR.resolve() not in target.parents and target != WEB_DIR.resolve():
            self.send_error(HTTPStatus.FORBIDDEN)
            return
        if not target.is_file():
            self.send_error(HTTPStatus.NOT_FOUND)
            return
        mime, _ = mimetypes.guess_type(str(target))
        content_type = mime or "application/octet-stream"
        if content_type.startswith("text/") or content_type in ("application/javascript", "application/json"):
            content_type += "; charset=utf-8"
        data = target.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path

        if path == "/api/state":
            try:
                self._send_json(STATE.snapshot())
            except Exception as exc:
                self._send_json({"error": str(exc)}, status=HTTPStatus.INTERNAL_SERVER_ERROR)
            return

        if path == "/api/report":
            output_dir = STATE.resolve_output_dir()
            report_path = output_dir / "提交检查报告.csv"
            if not report_path.is_file():
                self._send_json({"error": "尚未生成检查报告，请先执行扫描。"}, status=HTTPStatus.NOT_FOUND)
                return
            data = report_path.read_bytes()
            encoded_name = urllib.parse.quote("提交检查报告.csv")
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/csv; charset=utf-8")
            self.send_header("Content-Disposition", f"attachment; filename*=UTF-8''{encoded_name}")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return

        self._serve_static(path)

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path

        try:
            body = self._read_json_body()
        except Exception as exc:
            self._send_json({"error": f"请求体 JSON 解析失败: {exc}"}, status=HTTPStatus.BAD_REQUEST)
            return

        if path == "/api/config":
            try:
                saved = STATE.save_config(body)
                self._send_json({"config": saved, "state": STATE.snapshot()})
            except Exception as exc:
                self._send_json({"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
            return

        if path == "/api/scan":
            try:
                if body.get("config"):
                    STATE.save_config(body["config"])
                STATE.run_scan_once()
                self._send_json(STATE.snapshot())
            except Exception as exc:
                self._send_json({"error": str(exc), "state": STATE.snapshot()}, status=HTTPStatus.BAD_REQUEST)
            return

        if path == "/api/monitor/start":
            try:
                if body.get("config"):
                    STATE.save_config(body["config"])
                interval = body.get("interval")
                snapshot = STATE.start_monitor(interval=interval)
                self._send_json(snapshot)
            except Exception as exc:
                self._send_json({"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
            return

        if path == "/api/monitor/stop":
            snapshot = STATE.stop_monitor(notice="已手动停止定时监控。")
            self._send_json(snapshot)
            return

        if path == "/api/pick-path":
            kind = body.get("kind", "dir")
            initial = body.get("initial", "")
            try:
                selected = pick_local_path(kind, initial)
                self._send_json({"path": selected})
            except Exception as exc:
                self._send_json({"error": f"打开路径选择对话框失败: {exc}"}, status=HTTPStatus.INTERNAL_SERVER_ERROR)
            return

        if path == "/api/open-output":
            try:
                output_dir = STATE.resolve_output_dir()
                output_dir.mkdir(parents=True, exist_ok=True)
                if os.name == "nt":
                    os.startfile(str(output_dir))
                self._send_json({"output_dir": str(output_dir)})
            except Exception as exc:
                self._send_json({"error": f"无法打开输出目录: {exc}"}, status=HTTPStatus.INTERNAL_SERVER_ERROR)
            return

        if path == "/api/open-path":
            raw_path = str(body.get("path", "")).strip()
            if not raw_path:
                self._send_json({"error": "路径不能为空"}, status=HTTPStatus.BAD_REQUEST)
                return
            try:
                target = collectFile.resolve_path(raw_path, BASE_DIR).resolve()
                if not STATE.is_path_allowed(target):
                    self._send_json({"error": "仅允许打开当前任务关联目录内的文件或文件夹"}, status=HTTPStatus.FORBIDDEN)
                    return
                if not target.exists():
                    self._send_json({"error": f"路径不存在: {target}"}, status=HTTPStatus.NOT_FOUND)
                    return
                if os.name == "nt":
                    if target.is_file():
                        subprocess.Popen(["explorer", "/select,", str(target)])
                    else:
                        os.startfile(str(target))
                self._send_json({"path": str(target)})
            except Exception as exc:
                self._send_json({"error": f"无法打开目录: {exc}"}, status=HTTPStatus.INTERNAL_SERVER_ERROR)
            return

        self._send_json({"error": f"未知接口: {path}"}, status=HTTPStatus.NOT_FOUND)


def create_http_server(host: str, preferred_port: int):
    """优先绑定目标端口；若端口被系统保留或占用，则自动回退到可用端口。"""
    candidate_ports = [preferred_port]
    if preferred_port > 0:
        for offset in (10000, 20000, 1, 2, 100):
            port = preferred_port + offset
            if 1024 <= port <= 65535 and port not in candidate_ports:
                candidate_ports.append(port)
        candidate_ports.append(0)

    retryable_errno = {errno.EACCES, errno.EADDRINUSE}
    retryable_winerror = {10013, 10048}
    last_exc = None

    for port in candidate_ports:
        try:
            server = ThreadingHTTPServer((host, port), CollectHandler)
            return server, server.server_port
        except OSError as exc:
            last_exc = exc
            if exc.errno in retryable_errno or getattr(exc, "winerror", None) in retryable_winerror:
                continue
            raise

    raise last_exc


def main():
    parser = argparse.ArgumentParser(description="学生答卷收集与核验 Web 控制台")
    parser.add_argument("--host", default="127.0.0.1", help="监听地址，默认 127.0.0.1")
    parser.add_argument("--port", type=int, default=8765, help="监听端口，默认 8765（被占用或被系统保留时自动切换）")
    parser.add_argument("--no-browser", action="store_true", help="启动时不自动打开浏览器")
    args = parser.parse_args()

    server, actual_port = create_http_server(args.host, args.port)
    url = f"http://{args.host}:{actual_port}"
    if args.port > 0 and actual_port != args.port:
        print(f"提示: 端口 {args.port} 不可用（可能被占用或落入系统保留端口段），已自动切换至 {actual_port}")
    print(f"答卷收集控制台已启动: {url}")
    print("按 Ctrl+C 停止服务。")

    if not args.no_browser:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n正在停止服务...")
    finally:
        STATE.stop_monitor()
        server.server_close()


if __name__ == "__main__":
    main()
