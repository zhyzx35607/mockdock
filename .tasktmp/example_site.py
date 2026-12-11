from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class ExampleHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/":
            body = b"""<!doctype html><html><body><main>HAR capture example</main>
<script>
async function capture() {
  const results = await Promise.all([
    fetch('/api/products?category=coffee'),
    fetch('/api/no-body'),
    fetch('/api/items', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({name: 'latte'})})
  ]);
  document.body.dataset.captureStatus = results.map(response => response.status).join(',');
}
capture();
</script></body></html>"""
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if self.path == "/api/products?category=coffee":
            self._json_response(
                206,
                b'{"items":[{"id":"bean-7","name":"Light Roast"}],"category":"coffee"}',
                "application/vnd.mockdock.example+json",
                set_cookie=True,
            )
            return
        if self.path == "/api/no-body":
            self.send_response(204)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            return
        self.send_error(404)

    def do_POST(self):
        if self.path != "/api/items":
            self.send_error(404)
            return
        self.rfile.read(int(self.headers.get("Content-Length", "0")))
        self._json_response(201, b'{"id":"item-42","created":true}', "application/json", set_cookie=True)

    def _json_response(self, status, body, content_type, set_cookie=False):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        if set_cookie:
            self.send_header("Set-Cookie", "server_session=SET_COOKIE_SENTINEL; Path=/; SameSite=Lax")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format, *args):
        pass


ThreadingHTTPServer(("127.0.0.1", 18091), ExampleHandler).serve_forever()
