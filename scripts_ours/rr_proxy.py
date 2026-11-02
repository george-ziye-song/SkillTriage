#!/usr/bin/env python3
"""极简轮询代理:把 /v1/* 的请求轮流转发到多个 vLLM 后端(非流式 JSON);连接失败换下一个。用法:rr_proxy.py <listen_port> <backend_port> [<backend_port> ...]"""
import sys, itertools, threading, urllib.request, urllib.error, http.server, socketserver
LISTEN = int(sys.argv[1]); BACKENDS = [int(p) for p in sys.argv[2:]]; _rr = itertools.cycle(range(len(BACKENDS))); _lock = threading.Lock()
def pick():
    with _lock: return next(_rr)
class H(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    def log_message(self, *a): pass
    def _fwd(self, method):
        n = int(self.headers.get("Content-Length") or 0); body = self.rfile.read(n) if n else None
        start = pick(); order = [BACKENDS[(start + i) % len(BACKENDS)] for i in range(len(BACKENDS))]   # 每个请求只取一次轮询位(之前每次循环都 pick,永远落在同一台)
        last = None
        for port in order:
            req = urllib.request.Request(f"http://127.0.0.1:{port}{self.path}", data=body, method=method)
            for k in ("Content-Type", "Authorization", "Accept"):
                v = self.headers.get(k)
                if v: req.add_header(k, v)
            try:
                with urllib.request.urlopen(req, timeout=3600) as r:
                    data = r.read(); self.send_response(r.status); self.send_header("Content-Type", r.headers.get("Content-Type", "application/json")); self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data); return
            except urllib.error.HTTPError as e:
                data = e.read(); self.send_response(e.code); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data); return
            except Exception as e: last = e; continue
        msg = f'{{"error":"all backends failed: {last}"}}'.encode(); self.send_response(502); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(msg))); self.end_headers(); self.wfile.write(msg)
    def do_POST(self): self._fwd("POST")
    def do_GET(self): self._fwd("GET")
class S(socketserver.ThreadingMixIn, http.server.HTTPServer): daemon_threads = True; allow_reuse_address = True
print(f"rr_proxy :{LISTEN} -> {BACKENDS}", flush=True); S(("127.0.0.1", LISTEN), H).serve_forever()
