# mockdock

Mockdock 根据 OpenAPI 文档启动本地模拟 API。开发者可以为同一个接口定义多组具名响应场景，通过 CLI 参数、HTTP 请求或网页试请求切换场景，并检查模拟服务实际返回的状态码、响应头和响应体。

## 功能

- 读取 OpenAPI 3.x JSON 或 YAML 文档并提供真实 HTTP 接口。
- 使用 `x-mockdock-scenarios` 为接口配置成功、空结果和业务错误等响应场景。
- 在网页中查看接口详情、选择场景、发送请求并查看响应。
- 未配置场景的接口继续使用 OpenAPI 响应示例生成默认响应。

## 安装与启动

需要 Python 3.10 或更高版本。在仓库根目录安装依赖并启动示例服务：

```sh
python3 -m pip install -r requirements.txt
python3 -m mockdock --文档 examples/openapi.yaml --主机 127.0.0.1 --端口 8000
```

启动后打开 <http://127.0.0.1:8000/> 使用网页界面。示例包含 `GET /users` 多场景接口、从 `$ref` 读取响应样例的图书接口，以及未单独配置场景的 `GET /api/profile`。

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
curl 'http://127.0.0.1:8000/users?__scenario=empty'
curl 'http://127.0.0.1:8000/users?__scenario=business-error'
```

或使用请求头选择场景：

```sh
curl -H 'X-Mockdock-Scenario: business-error' http://127.0.0.1:8000/users
```

CLI 的 `--场景` 为启动服务时设置的全局场景。当该场景存在于当前接口时会优先使用，否则使用接口配置的默认场景。请求中的 `__scenario` 或 `X-Mockdock-Scenario` 优先级最高，可以按单次请求切换场景。

## 验证

运行项目检查与功能测试：

```sh
python3 -m unittest discover -s tests -v
```

启动示例服务后，可用上述 `curl` 命令确认成功、空结果和业务错误场景会返回不同的真实 HTTP 响应。
