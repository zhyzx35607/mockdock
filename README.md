# Mockdock

Mockdock 可以根据 OpenAPI 文档启动本地模拟 API。提供文档文件后即可查看路由、发送试请求，并用固定示例或响应结构生成 JSON 返回值。

## 安装

需要 Python 3.10 或更高版本。在仓库根目录运行：

```bash
python3 -m pip install -e .
```

## 一键体验

使用仓库自带的图书 API 示例启动服务：

```bash
mockdock --spec examples/openapi.yaml --port 8000
```

也可以通过 Python 模块启动：

```bash
python3 -m mockdock --spec examples/openapi.yaml --port 8000
```

启动后，终端会列出可用路由。默认只监听本机地址 `127.0.0.1`。打开 <http://127.0.0.1:8000/> 可以浏览接口、查看请求和响应示例，并发送试请求。

## 请求示例

获取图书列表：

```bash
curl http://127.0.0.1:8000/api/books
```

获取指定图书：

```bash
curl http://127.0.0.1:8000/api/books/book-001
```

新增图书：

```bash
curl -X POST http://127.0.0.1:8000/api/books \
  -H 'Content-Type: application/json' \
  -d '{"title":"新书","author":"李四"}'
```

模拟响应优先采用 OpenAPI 响应中定义的 `example` 或 `examples`。没有示例时，Mockdock 会按响应 JSON Schema 生成基本数据。请求示例来自 `requestBody` 中的示例定义。

## 使用自己的 OpenAPI 文档

```bash
mockdock --spec ./openapi.yaml --port 9000
```

Mockdock 支持 OpenAPI 3.x 的 JSON 或 YAML 文档。服务启动后，可直接向文档中的路径和 HTTP 方法发送请求，或在网页中选择路由试调。按 `Ctrl+C` 停止服务。
