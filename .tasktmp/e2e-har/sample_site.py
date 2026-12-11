from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/":
            body = '''<!doctype html><meta charset="utf-8"><title>HAR 示例站点</title><p id="done">等待请求</p><script>
            (async () => {
              const catalog = await fetch('/api/catalog?category=coffee&tag=dark&tag=whole', {
                credentials: 'include', headers: {Authorization: 'Bearer har-private-token'}
              });
              window.catalog = await catalog.json();
              const empty = await fetch('/api/no-content', {
                credentials: 'include', headers: {Authorization: 'Bearer har-private-token'}
              });
              const readme = await fetch('/api/readme');
              window.readme = await readme.text();
              document.querySelector('#done').textContent = '已完成 ' + catalog.status + ' ' + empty.status + ' ' + readme.status;
            })();
            </script>'''.encode('utf-8')
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Set-Cookie", "session=har-private-cookie; HttpOnly; SameSite=Lax; Path=/")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        elif self.path.startswith("/api/catalog?"):
            body = json.dumps({"source": "browser", "items": [{"id": "sku-7", "name": "Filter coffee"}], "category": "coffee"}, ensure_ascii=False).encode()
            self.send_response(201)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Set-Cookie", "response=har-private-set-cookie; HttpOnly; Path=/")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        elif self.path == "/api/no-content":
            self.send_response(204)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.end_headers()
        elif self.path == "/api/readme":
            body = "这是来自真实浏览器网络记录的纯文本响应。".encode("utf-8")
            self.send_response(202)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        else:
            self.send_error(404)
    def log_message(self, *_):
        pass

ThreadingHTTPServer(("127.0.0.1", int(os.environ["PORT"])), Handler).serve_forever()
