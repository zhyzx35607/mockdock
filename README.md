# mockdock

Mockdock 根据 OpenAPI 文档启动本地模拟 API。开发者可以为同一个接口定义多组具名响应场景，通过 CLI 参数、HTTP 请求或网页试请求切换场景，并检查模拟服务实际返回的状态码、响应头和响应体。

## 功能

- 读取 OpenAPI 3.x JSON 或 YAML 文档并提供真实 HTTP 接口。
- 使用 `x-mockdock-scenarios` 为接口配置成功、空结果和业务错误等响应场景。
- 在网页中查看接口详情、选择场景、发送请求并查看响应。
- 未配置场景的接口继续使用 OpenAPI 响应示例生成默认响应。
- 在接口详情中根据 OpenAPI 参数和请求体定义生成请求示例，支持路径、查询、请求头、Cookie 参数与请求体。
- 一键将示例填入试请求表单，或复制当前请求内容后用于终端和客户端代码。

## 安装与启动

需要 Python 3.10 或更高版本。在仓库根目录安装依赖并启动示例服务：

```sh
python3 -m pip install -e .
python3 -m mockdock --文档 examples/openapi.yaml --主机 127.0.0.1 --端口 8000
```

启动后打开 <http://127.0.0.1:8000/> 使用网页界面。示例包含 `GET /users` 多场景接口、从 `$ref` 读取响应样例的图书接口，以及未单独配置场景的 `GET /api/profile`。

## 查看并发送请求示例

在接口列表中选择接口，详情页会按 OpenAPI 中的 `example`、`examples`、`default`、`enum` 和 schema 类型生成路径、查询、请求头、Cookie 参数及请求体的初始值。示例定义存在时会优先使用文档中的值；例如图书列表接口包含查询参数、请求头和 Cookie，图书详情接口包含路径参数，图书创建接口包含 JSON 请求体。数组和对象参数会按其 OpenAPI `style` 与 `explode` 配置序列化。

点击“填入请求示例”可将文档生成的值填入试请求表单。检查或修改参数后点击“发送请求”，页面会向当前 Mockdock 服务发出真实 HTTP 请求并展示模拟响应。点击“复制请求”可复制包含当前路径、查询参数、请求头、Cookie 和请求体的 `curl` 命令，便于粘贴到终端或客户端代码中。浏览器试请求使用当前站点的 Cookie，复制的命令会包含文档中的 Cookie 参数。

完整的参数、请求体与响应示例见 [examples/openapi.yaml](examples/openapi.yaml)。启动示例服务后，选择带路径参数、查询参数或请求体的接口即可体验完整流程。

可以通过 `--场景` 为服务指定一个场景，例如：

```sh
python3 -m mockdock --文档 examples/openapi.yaml --端口 8000 --场景 empty
```

CLI 参数还支持 `-s`、`-p` 短参数和英文别名 `--spec`、`--host`、`--port`、`--scenario`。也可以继续使用 `python3 -m mockdock.server -s examples/openapi.yaml -p 8000` 启动服务。可用 `python3 -m mockdock --help` 查看中文参数说明。

## 配置响应场景

在 OpenAPI 的具体操作上添加 `x-mockdock-scenarios` 扩展。`default` 指定该接口默认场景，每个场景可设置说明、HTTP 状态码、响应头和任意 JSON 响应体：

```yaml
paths:
  /users:
    get:
      x-mockdock-scenarios:
        default: success
        scenarios:
          success:
            description: 返回用户列表
            status: 200
            body:
              items:
                - id: 101
                  name: 林晓
          empty:
            description: 没有匹配的用户
            status: 200
            body:
              items: []
          business-error:
            description: 用户服务暂时不可用
            status: 422
            headers:
              X-Error-Code: USER_QUERY_FAILED
            body:
              code: USER_QUERY_FAILED
              message: 用户服务暂时不可用
```

完整可运行定义见 [examples/openapi.yaml](examples/openapi.yaml)。不同接口可以定义各自的场景和默认场景。未提供场景扩展的接口会从 OpenAPI 响应示例中选择响应体。

## 切换场景并发送请求

在网页首页选择接口后，可以在路由详情和试请求区域选择场景。点击发送后，页面会向本地模拟服务发出真实 HTTP 请求并展示返回结果。

也可以直接请求接口，在查询参数 `__scenario` 中指定场景名：

```sh
curl -i 'http://127.0.0.1:8000/users'
curl -i 'http://127.0.0.1:8000/users?__scenario=empty'
curl -i 'http://127.0.0.1:8000/users?__scenario=business-error'
```

或使用请求头选择场景：

```sh
curl -i -H 'X-Mockdock-Scenario: business-error' http://127.0.0.1:8000/users
```

CLI 的 `--场景` 为启动服务时设置的全局场景。当该场景存在于当前接口时会优先使用，否则使用接口配置的默认场景。请求中的 `__scenario` 或 `X-Mockdock-Scenario` 优先级最高，可以按单次请求切换场景。

## 验证

按 CI 流程安装项目、运行场景功能测试和代码编译检查：

```sh
python -m pip install -e .
python -m unittest discover -s tests -v
python -m compileall -q mockdock tests
```

启动示例服务后，可用上述 `curl -i` 命令确认成功、空结果和业务错误场景返回不同的真实 HTTP 状态码、响应头和响应体。

官方 Petstore OpenAPI 实跑记录（2026-12-09）：从 Swagger Petstore 官方地址下载 OpenAPI 文档并启动服务：

```sh
curl -fsSL https://petstore3.swagger.io/api/v3/openapi.json -o /tmp/mockdock-petstore-openapi.json
python3 -u -m mockdock --文档 /tmp/mockdock-petstore-openapi.json --主机 127.0.0.1 --端口 0
# Mockdock 已启动：http://127.0.0.1:34797/
```

该文档为 OpenAPI 3.0.4，包含 13 条路径；服务的 `/_mockdock/routes` 返回 19 个接口。使用 Chromium 通过网页实测：在 `GET /pet/{petId}` 详情中将路径值改为 `999` 后点击“填入请求示例”，表单恢复为 `petId=1`，发送的实际请求为 `GET /pet/1` 并收到 `200 OK`；在 `GET /pet/findByStatus` 中将查询值改为 `sold` 后填入示例，表单恢复为 `status=available`，实际请求 `GET /pet/findByStatus?status=available` 返回 `200 OK`；在 `PUT /user/{username}` 中改动路径和 JSON 请求体后填入示例，表单恢复为 `username=示例名称` 和 OpenAPI 文档中的 JSON 示例，实际请求返回 `200 OK`。点击“复制请求”并读取浏览器剪贴板，内容为带 URL 编码路径、`Content-Type: application/json` 和 JSON 请求体的 `curl -X PUT` 命令。浏览器没有 JavaScript 错误。以上响应由以官方文档启动的本地 Mockdock 服务按文档响应示例返回。

Chromium 实跑记录（2026-12-08）：执行上方启动命令并将端口设为 `0` 后，服务监听在 `127.0.0.1:44891`。在接口详情页选择 `POST /api/books`，将请求体改写后点击“填入请求示例”，表单恢复为 `{"title":"新书","author":"李四"}`；点击“发送请求”后，实际网络响应为 `201 Created`，响应体为 `{"id":"book-003","title":"新书","author":"李四"}`。随后选择 `GET /api/books`，将 `page` 从 `99` 改回示例值 `2` 并发送，实际请求携带 `q=百年孤独&page=2`，收到 `200 OK` 和文档中的图书列表响应。浏览器记录到 POST、GET 的网络状态分别为 `201`、`200`，没有页面 JavaScript 错误。这些是示例服务按 OpenAPI 返回的静态响应示例。
