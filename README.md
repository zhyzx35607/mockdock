# Mockdock

Mockdock 根据 OpenAPI 文档启动本地模拟 API，并提供网页试请求入口。接口可配置多组具名响应场景，让前端开发者无需修改接口文档，就能演练成功、空结果和业务错误等情况。

## 功能

- 读取 OpenAPI 3.x JSON 或 YAML 文档并提供真实 HTTP 接口。
- 使用 `x-mockdock-scenarios` 为每个操作配置场景名称、说明、状态码、响应头和响应体。
- 在网页路由详情和试请求区域切换场景，并向本地模拟服务发送真实请求。
- 在网页中编排多步接口流程，引用前一步响应字段，并逐步查看请求与响应。
- 通过中文 CLI 参数设置全局默认场景，也可在单次 HTTP 请求中指定场景。
- 根据 OpenAPI 参数和请求体定义生成请求示例，支持路径、查询、请求头、Cookie 参数及请求体；可填入示例或复制 `curl` 请求。
- 未配置具名场景的接口继续使用 OpenAPI 响应示例或 Schema 生成默认响应。

## 安装与启动

需要 Python 3.10 或更高版本。在仓库根目录安装并启动内置示例：

```sh
python3 -m pip install -e .
python3 -m mockdock --文档 examples/openapi.yaml --主机 127.0.0.1 --端口 8000
```

打开 <http://127.0.0.1:8000/> 查看路由并试请求。示例中的 `GET /users` 配有成功、空结果和业务错误场景，其他接口展示无场景时的 OpenAPI 默认响应行为。

也可以在启动时设置全局默认场景：

```sh
python3 -m mockdock --文档 examples/openapi.yaml --主机 127.0.0.1 --端口 8000 --场景 empty
```

全局场景只应用于配置了同名场景的接口；其他接口继续使用各自默认场景或 OpenAPI 响应。中文参数同时支持 `-s`、`-p` 短参数，英文别名为 `--spec`、`--host`、`--port`、`--scenario`。运行 `python3 -m mockdock --help` 查看帮助，也可使用 `python3 -m mockdock.server --文档 examples/openapi.yaml --端口 8000` 启动。

## 配置响应场景

在 OpenAPI 的具体操作上添加 `x-mockdock-scenarios` 扩展。`default` 指定该接口的默认场景；每个场景可设置说明、HTTP 状态码、响应头和 JSON 响应体：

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

完整示例见 [examples/openapi.yaml](examples/openapi.yaml)。场景属于具体的 HTTP 操作，因此同一路径的不同方法可以配置不同场景。未设置具名场景的旧 OpenAPI 接口仍可直接使用。

## 切换场景并发送请求

网页首页选择路由后，可在接口详情和“试请求”区域选择场景。选择后页面会立即向本地模拟 API 发出真实 HTTP 请求，并展示返回状态码和响应体。

也可以通过查询参数切换单次请求，无需重启服务：

```sh
curl -i 'http://127.0.0.1:8000/users'
curl -i 'http://127.0.0.1:8000/users?__scenario=empty'
curl -i 'http://127.0.0.1:8000/users?__scenario=business-error'
```

或通过请求头选择场景：

```sh
curl -i -H 'X-Mockdock-Scenario: business-error' http://127.0.0.1:8000/users
```

单次请求中的 `X-Mockdock-Scenario` 或 `__scenario` 优先于 CLI 全局场景；同时提供时请求头优先。若请求指定的场景不属于当前接口，会尝试 CLI 全局场景，再回退到接口 `default`；没有场景配置的接口使用 OpenAPI 默认响应。

## 编排多步接口流程

打开首页并选择“流程演练”，即可导入、编辑、保存和运行多个接口请求。先启动示例服务，再打开 [examples/scenario-sequence.json](examples/scenario-sequence.json) 并导入。点击“运行流程”后，页面按步骤发送请求，并逐步展示每一步使用的请求参数、HTTP 状态码和响应内容。

流程文件使用 JSON 格式，包含流程名称和步骤列表。每个步骤可以设置 `id`、名称、HTTP 方法、路径、请求头、查询参数、请求体和场景。后续步骤可以使用模板 `{{steps.<步骤 id>.body.<字段路径>}}` 引用前一步响应体中的值。数组索引使用点号数字，例如 `{{steps.book_list.body.0.id}}`。完整模板会保留响应值的数据类型，也可以嵌入路径或请求体字符串中。示例先读取图书列表，再用第一本书的编号查询详情，最后把详情中的书名和作者填入新增请求。

```json
{
  "name": "图书列表到详情",
  "steps": [
    {
      "id": "book_list",
      "name": "查询图书列表",
      "method": "GET",
      "path": "/api/books"
    },
    {
      "id": "book_detail",
      "name": "查询列表中的第一本图书",
      "method": "GET",
      "path": "/api/books/{{steps.book_list.body.0.id}}"
    },
    {
      "id": "copy_book",
      "name": "提交这本图书的信息",
      "method": "POST",
      "path": "/api/books",
      "body": {
        "title": "{{steps.book_detail.body.title}}",
        "author": "{{steps.book_detail.body.author}}"
      }
    }
  ]
}
```

网页保存的流程会保留在当前模拟服务进程中，服务重启后可以重新导入 JSON 文件。编辑器也支持直接调整步骤和请求内容，再运行查看完整流程。

## 配置 Webhook 并查看回调

在网页首页的 Webhook 区域填写接收地址并保存。之后对任一模拟接口发送真实 HTTP 请求，Mockdock 会向该地址发送包含事件编号、触发请求和模拟响应的 JSON 回调。网页会记录发送时间、请求头、请求体和接收端响应；选择事件可查看详情、复制回调请求内容，失败事件可手动重放。

仓库提供无需外部服务的本地接收示例。先在一个终端启动接收端：

```sh
python3 examples/webhook_receiver.py --主机 127.0.0.1 --端口 9000
```

在 Mockdock 网页中将回调地址设为 `http://127.0.0.1:9000/webhook`，再从网页试请求或直接触发模拟接口，例如：

```sh
curl -i -X POST http://127.0.0.1:8000/api/books \
  -H 'Content-Type: application/json' \
  -d '{"title":"Webhook 演示"}'
```

本地接收端会在终端显示收到的事件并返回 `202`。若接收端暂时不可用，失败记录会保留在网页中，启动接收端后即可重放。

## 检查与测试

按 CI 流程安装项目、运行场景功能测试和代码编译检查：

```sh
python -m pip install -e .
python -m unittest discover -s tests -v
python -m compileall -q mockdock tests
```

测试会通过中文 CLI 启动示例服务，检查场景请求、Webhook 回调及多步图书流程的字段传递和响应，同时检查网页入口。
