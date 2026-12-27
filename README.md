# Mockdock：本地 API 模拟与请求重放

Mockdock 根据 OpenAPI 文档或浏览器导出的 HAR 文件创建本地模拟 API。通过管理网页可以编辑路由和响应、发送真实 HTTP 请求、查看请求记录，并重放历史请求或编辑后重放；也可选择两条历史记录，只读并列比较响应状态、耗时和正文差异。它还支持响应场景、请求规则、业务状态、多步流程和 Webhook，也可以将路由导出为 OpenAPI 3.x 文档或 Postman 集合。

## 首次安装与启动

需要 Python 3.10 或更高版本。打开终端进入仓库根目录，创建并启用虚拟环境后安装 Mockdock：

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e .
```

Windows PowerShell 可将第一条命令改为 `py -m venv .venv`，并用 `.venv\Scripts\Activate.ps1` 启用虚拟环境；然后同样运行 `python -m pip install -e .`。

在仓库根目录启动仓库自带的 OpenAPI 示例：

```sh
python -m mockdock --文档 examples/openapi.yaml --主机 127.0.0.1 --端口 8000
```

启动命令会在前台运行服务。保持这个终端开启，在浏览器访问 <http://127.0.0.1:8000/> 管理路由；也可在另一个终端发送 JSON 请求：

```sh
curl -i -X POST http://127.0.0.1:8000/api/books \
  -H 'Content-Type: application/json' \
  -d '{"title":"新书","author":"李四"}'
```

示例接口返回 HTTP 201，JSON 正文如下：

```json
{
  "id": "book-003",
  "title": "新书",
  "author": "李四"
}
```

结束使用时，在运行服务的终端按 `Ctrl+C`。如果启动时报端口 `8000` 已被占用，不必结束其他程序；将启动命令的端口改为未占用的端口（例如 `--端口 8001`），之后把浏览器和请求地址中的 `8000` 一并改成 `8001`。

## 命令行帮助

在已安装项目的 Python 环境中，以下两条命令均可查看中文用法、参数说明和示例，无需先启动服务：

```sh
python -m mockdock --help
mockdock --help
```

中文参数与英文别名等价，也可以混用。常用参数如下；完整参数以 `--help` 输出为准：

| 中文参数 | 英文别名 | 用途 |
| --- | --- | --- |
| `--文档`、`--导入-openapi` | `--spec` | 读取 OpenAPI JSON/YAML 文件并启动模拟服务。 |
| `--主机` | `--host` | 设置监听地址，默认为 `127.0.0.1`。 |
| `--端口` | `--port` | 设置监听端口，默认为 `8000`，也可使用 `-p`。 |
| `--场景` | `--scenario` | 设置全局默认响应场景，单次请求可以显式覆盖。 |
| `--管理地址` | `--management-url` | 指定已运行服务的地址，供场景切换、WorkBuddy 和顺序播放管理操作使用。 |
| `--查看场景` | `--show-global-scenario` | 通过管理地址查看当前全局场景和可用场景。 |
| `--设置全局场景` | `--set-global-scenario` | 通过管理地址切换运行中服务的全局场景，无需重启。 |
| `--清除全局场景` | `--clear-global-scenario` | 清除运行中服务的全局场景，恢复各路由的默认响应。 |
| `--查看-顺序播放` | `--list-ordered-response-playback` | 查看路由的播放配置和当前进度。 |
| `--复位-顺序播放` | `--reset-ordered-response-playback` | 按路由 ID 重置进度，不修改已保存的播放配置。 |

查看、配置、复位或清除顺序播放时，需先启动服务，并同时传入 `--管理地址`；这些管理操作不能与用于启动服务的 `--文档` 参数同时使用。完整命令见[失败后重试示例](#演示失败后重试成功)。帮助中还包含验收用例、WorkBuddy 管理、Postman 集合导出和 OpenAPI 文档导出的参数与示例。

## 管理页面文案与操作

服务启动后，在浏览器打开 `http://127.0.0.1:8000/`；若修改了端口，请使用对应地址。页面中的主要入口、按钮和提示使用简体中文，常用操作如下：

| 页面文案 | 位置与操作 |
| --- | --- |
| 接口试跑 | 顶部导航入口。选择路由、编辑请求并发送，查看真实 HTTP 状态码和响应正文。 |
| 导入 OpenAPI、导入 HAR | 顶部导航入口。上传对应格式的文件，预览并选择需要导入的接口，再保存到当前服务。 |
| 全局响应场景、运行中的全局场景 | 路由列表上方的全局选择器。选择后影响后续真实 API 请求，不修改接口默认配置或当前单次试发选择；“当前全局场景”显示服务实际状态。 |
| 刷新场景 | 重新读取服务的全局场景和可用场景。若通过 CLI 或管理 API 修改了场景，回到页面后点击此按钮即可更新状态。 |
| 响应场景 | 路由详情中的单次试发选择与编辑区域。这里的具名场景只影响当前试请求；演示响应序列时选择“按顺序播放”，不会替代上方的全局场景。 |
| 按顺序播放、添加步骤 | 路由详情中的播放面板。为每步选择已启用的响应场景并设置重复次数，结束方式可选“保持最后一步”或“循环播放”。 |
| 保存顺序 | 保存播放配置，并让后续真实请求从第 1 步开始推进。 |
| 重置播放进度 | 让下一次真实请求回到第 1 步，保留已经保存的步骤和结束方式。 |
| 请求日志、直接重放、编辑后重放 | 查看已有请求；重放会发送新的真实请求并新增记录，不覆盖原记录。 |
| 选择对比、对比已选请求 | 在“请求日志”中选择两条记录并只读比较响应状态、耗时和正文差异；不会发送请求或修改请求历史。 |
| 复制 cURL、复制 Python、复制 JavaScript、下载示例 | 在路由详情中复制或下载当前请求的调用示例；复制和下载本身不会发送请求。 |

若出现“每一步都必须选择一个已启用的响应场景。”，请重新选择或启用对应场景；若出现“重复次数必须是大于 0 的整数。”，请修正次数后重新保存。试跑提示“本次试请求将按顺序播放；真实请求会推进此路由的响应序列”时，页面发送的试请求与命令行请求共享进度；重新演示前可点击“重置播放进度”。

## 一键运行请求记录与直接重放示例

安装依赖后，在仓库根目录执行：

```sh
python scripts/smoke_mockdock_request_replay.py
```

此冒烟验证会通过真实 Chromium 浏览器操作管理页面。当前环境已预装 Chromium，首次运行前只需在当前 Python 环境安装 Playwright 包：

```sh
python -m pip install playwright
```

脚本会自动创建临时 OpenAPI 文件并启动本地服务，发送源请求后在“请求日志”中核对编辑器载入的原请求方法、路径、查询参数、请求头和正文，再通过页面直接重放该请求。它会检查重放响应和新请求记录，并确认源记录及路由配置保持不变。脚本结束时会关闭服务并清理临时文件；GitHub Actions 会自动准备 Playwright 和 Chromium。

也可以在网页中手动体验：启动上面的示例服务后，发送一条真实请求，例如：

```sh
curl 'http://127.0.0.1:8000/api/books?source=quick-start' \
  -H 'Content-Type: application/json' \
  -H 'Authorization: Bearer example-token' \
  --data-raw '{"title":"星际旅行","author":"林晓"}'
```

打开 <http://127.0.0.1:8000/>，点击顶部“请求日志”，最近收到的请求会列在记录列表中。展开刚才的记录并点击“直接重放”，页面会显示本次 HTTP 状态码和响应正文，同时新增重放记录并保留原记录；若要修改请求字段，再使用“编辑后重放”。敏感字段会脱敏显示，记录仅保存在当前进程中，重启服务后清空。完整说明见[查看与重放模拟请求](#查看与重放模拟请求)。

## 一键验证请求规则示例

安装依赖后，在仓库根目录运行：

```sh
python scripts/smoke_request_header_scenarios.py
python scripts/smoke_request_variants.py
```

第一个脚本会创建临时 OpenAPI 文件，启动临时 Mockdock 服务，再通过真实 HTTP 请求验证请求头规则命中、规则未命中时的默认响应和请求日志。第二个脚本验证同一路由可按查询参数或请求头选择不同响应，并在条件均未命中时返回默认响应。两个脚本都会自动关闭服务并清理临时文件，无需预先启动 Mockdock。

如需验证完整条件响应流程，首次运行前在当前 Python 环境安装 Playwright 包，再运行浏览器冒烟脚本。当前环境已预装 Chromium：

```sh
python -m pip install playwright
python scripts/smoke_conditional_mock_responses.py
```

此脚本通过真实 Chromium 浏览器操作管理页面配置并保存规则，再发送真实 HTTP 请求，覆盖请求方法、查询参数和请求头组合条件、规则优先级、默认响应回退，以及服务重启后的规则与响应恢复。脚本会自动创建临时文档、启动并关闭服务及清理临时文件，无需预先启动 Mockdock。

## 功能与文档导航

- [命令行帮助](#命令行帮助) 与 [管理页面文案与操作](#管理页面文案与操作)：核对参数别名、页面入口和常用按钮。
- [复制即跑的商品场景切换示例](#演示商品场景一键切换)：同时切换商品列表与详情的成功、空结果和失败响应，健康检查保持不变。
- [复制即跑的 503 → 503 → 200 重试示例](#演示失败后重试成功)：先启动服务，再连续请求同一路由，查看两次失败后恢复成功的响应与播放进度。
- [OpenAPI 导入和编辑](#导入-openapi-文件生成路由)：从文档生成路由、预览、编辑并保存。
- [查看并编辑后重放请求](#查看与重放模拟请求)：浏览请求记录，导出选中记录为 HAR，编辑请求并重放，对比原始响应和重放响应。
- [本地发送两次请求并比较响应](#本地发送两次请求并比较响应)：用两个真实请求生成记录，在“请求日志”中选择并并列比较响应。
- [从 HAR 导入接口](#从浏览器-har-导入接口) 和 [从 curl 创建路由](#从-curl-创建-mock-路由)。
- [配置响应场景](#在路由详情管理响应场景)、[响应模板](#在-mock-响应中引用请求参数)、[请求规则](#按请求内容返回不同订单结果) 与 [连续响应和客户端重试演示](#演示订单状态轮询与连续响应)。
- [按 JSON 字段匹配库存结果](#按-json-字段匹配库存结果)：使用 `POST /api/stock/check` 按顶层 `sku` 选择库存响应，并演示敏感字段脱敏。
- [一键验证请求规则](#一键验证请求规则示例)：不启动常驻服务，运行真实 HTTP 或管理页面浏览器冒烟检查。
- [导出 Postman 集合](#导出-postman-集合) 或 [导出 OpenAPI 文档](#导出-openapi-文档)。
- [检查与测试](#检查与测试)。

## WorkBuddy 本地模型与故障回放

WorkBuddy 演示使用 Mockdock 本地提供的模型别名，不会查询或代表任何模型供应商的真实模型目录。先按上面的安装步骤安装依赖并启动 Mockdock；以下命令中的管理地址指向这个本地服务：

```sh
python -m pip install -e .
python -m mockdock --文档 examples/openapi.yaml --主机 127.0.0.1 --端口 8000
```

在另一个终端查看本地演示模型目录，并切换当前演示模型：

```sh
python -m mockdock --管理地址 http://127.0.0.1:8000 --查看-workbuddy
python -m mockdock --管理地址 http://127.0.0.1:8000 --选择模型 workbuddy-local-fast
```

`workbuddy-local` 和 `workbuddy-local-fast` 是 Mockdock 提供的本地演示别名，不是供应商实际库存中的模型名称。可以切换场景来演练成功、限流和超时路径；`rate_limit` 用于验证 HTTP 429 处理，`timeout` 用于验证超时后的回退处理，`success` 用于成功路径：

```sh
python -m mockdock --管理地址 http://127.0.0.1:8000 --选择-workbuddy-场景 rate_limit
python -m mockdock --管理地址 http://127.0.0.1:8000 --选择-workbuddy-场景 timeout
python -m mockdock --管理地址 http://127.0.0.1:8000 --选择-workbuddy-场景 success
```

WorkBuddy 管理配置使用 `GET` / `PUT /_mockdock/workbuddy`；本地模型目录可通过 `GET /v1/models` 查看，聊天补全请求发送到 `POST /v1/chat/completions`。客户端可以在不同场景下调用聊天补全接口，验证自己的限流、超时及备用模型处理逻辑。

需要保存回放时，使用以下命令将脱敏后的 WorkBuddy 回放导出到指定文件：

```sh
python -m mockdock --管理地址 http://127.0.0.1:8000 --导出-workbuddy-replays workbuddy-replay.json
```

回放也可通过 `GET /_mockdock/workbuddy/replays/export` 获取 JSON；此管理 URL 不是供应商接口地址。导出文件会对敏感信息进行脱敏，分享前仍建议检查内容。

## 30 秒验证真实 HTTP 响应

保持服务在第一个终端运行，在另一个终端执行以下请求：

```sh
curl -i http://127.0.0.1:8000/users
curl -i 'http://127.0.0.1:8000/users?__scenario=empty'
curl -i -H 'X-Mockdock-Scenario: business-error' http://127.0.0.1:8000/users
```

预期结果依次为 HTTP 200 用户列表、HTTP 200 空列表，以及 HTTP 422 业务错误。第三个响应包含 `X-Error-Code: USER_QUERY_FAILED`。管理页也可在 `http://127.0.0.1:8000/` 打开“接口试跑”并选择 `GET /users`，在“响应场景”中切换场景；页面会自动发送试请求并显示实际状态码和响应正文。

## 配置同一路由的多个响应场景

在 OpenAPI 操作下添加 `x-mockdock-scenarios`，即可为同一个 HTTP 方法和路径定义多个响应。下面的完整 OpenAPI 文件为 `GET /users` 配置默认成功、空结果和业务错误三个场景：

```yaml
openapi: 3.0.3
info:
  title: 用户接口示例
  version: 1.0.0
paths:
  /users:
    get:
      summary: 查询用户列表
      responses:
        '200':
          description: 用户列表
          content:
            application/json:
              example:
                items: []
        '422':
          description: 用户查询业务错误
          content:
            application/json:
              example:
                code: USER_QUERY_FAILED
                message: 用户服务暂时不可用
      x-mockdock-scenarios:
        default: success
        scenarios:
          success:
            description: 返回两位示例用户
            status: 200
            body:
              items:
                - id: 101
                  name: 林晓
                - id: 102
                  name: 陈川
          empty:
            description: 查询成功，但没有匹配的用户
            status: 200
            body:
              items: []
          business-error:
            description: 模拟用户服务返回业务错误
            status: 422
            headers:
              X-Error-Code: USER_QUERY_FAILED
            body:
              code: USER_QUERY_FAILED
              message: 用户服务暂时不可用
```

将配置保存为 `openapi.yaml` 后，在仓库根目录安装项目依赖并启动：

```sh
python3 -m pip install -e .
python3 -m mockdock --文档 openapi.yaml --主机 127.0.0.1 --端口 8000
```

仓库中的 [examples/openapi.yaml](examples/openapi.yaml) 已包含这三个场景和其他接口示例，也可以按安装章节的命令直接运行。

## 真实 HTTP 请求切换场景

按安装章节启动示例服务后，普通 `GET /users` 请求使用 `success` 场景。前面的 `curl` 示例通过 `__scenario` 查询参数或 `X-Mockdock-Scenario` 请求头为单次请求选择场景，同时提供两者时以请求头为准。

启动时可用 `--场景` 设置全局场景，服务运行后也可通过管理 CLI、管理 API 或管理页面切换。以下命令让普通 `GET /users` 请求返回 HTTP 200 和空列表。

```sh
python3 -m mockdock --文档 examples/openapi.yaml --主机 127.0.0.1 --端口 8000 --场景 empty
```

选择默认响应时，定义并启用了同名场景的路由优先使用全局场景，管理页“试请求”也会初始选中该场景。更改并保存路由默认场景后，全局场景仍优先，单次请求仍可显式选择其他场景。请求指定的场景不可用时，尝试全局场景，再回退到路由默认场景。未配置具名场景的接口使用 OpenAPI 响应示例或 Schema 生成响应。

## 演示商品场景一键切换

此示例只使用现有的 OpenAPI `x-mockdock-scenarios` 配置，无需额外配置文件。商品列表和详情都提供 `success`、`empty`、`failure` 三个场景，默认均为 `success`；健康检查未声明具名场景，不参与切换。配置见 [examples/scenario_switch/openapi.yaml](examples/scenario_switch/openapi.yaml)。

| 接口 | `success` | `empty` | `failure` |
| --- | --- | --- | --- |
| `GET /api/products` | HTTP 200，`total: 2`，`items` 包含两件商品 | HTTP 200，`items: []`、`total: 0` | HTTP 503，`code: PRODUCT_SERVICE_UNAVAILABLE` |
| `GET /api/products/{productId}` | HTTP 200，`id: product-001`、`stock: 12` | HTTP 404，`code: PRODUCT_NOT_FOUND` | HTTP 503，`code: PRODUCT_SERVICE_UNAVAILABLE` |
| `GET /api/health` | HTTP 200，`status: ok` | 仍为 HTTP 200，`status: ok` | 仍为 HTTP 200，`status: ok` |

表格只列关键字段；每个场景的完整 JSON 响应正文、状态码和响应头见 [examples/scenario_switch/openapi.yaml](examples/scenario_switch/openapi.yaml)，也可在管理页面查看接口响应定义。

**终端 1：启动示例服务。** 先完成[首次安装](#首次安装与启动)，在仓库根目录启用虚拟环境后复制执行，并保持此终端运行：

```sh
python -m mockdock --文档 examples/scenario_switch/openapi.yaml --主机 127.0.0.1 --端口 8000
```

若端口已被占用，将启动命令中的端口改为 `8001`，并把以下所有管理地址和请求地址中的 `8000` 一并替换为 `8001`。结束演示时，在终端 1 按 `Ctrl+C`。

**终端 2：检查默认成功响应。** 在仓库根目录打开另一个终端并启用同一虚拟环境。以下命令均访问终端 1 启动的服务；`curl -i` 同时显示 HTTP 状态码、响应头和 JSON 正文：

```sh
python -m mockdock --管理地址 http://127.0.0.1:8000 --查看场景
curl -i http://127.0.0.1:8000/api/products
curl -i http://127.0.0.1:8000/api/products/product-001
```

未设置全局场景时，两条请求分别返回表中的 `success` 响应：列表 HTTP 200、`total: 2`，详情 HTTP 200、`stock: 12`。示例详情是固定响应，请使用 `product-001`；它不会根据不同商品编号查询真实数据。

**一键切到空结果。** 无需重启服务，设置一次全局场景后再请求两个接口：

```sh
python -m mockdock --管理地址 http://127.0.0.1:8000 --设置全局场景 empty
curl -i http://127.0.0.1:8000/api/products
curl -i http://127.0.0.1:8000/api/products/product-001
```

列表返回 HTTP 200、`items: []` 和 `total: 0`；详情返回 HTTP 404、`code: PRODUCT_NOT_FOUND`。

**一键切到失败，并核对不参与切换的接口。**

```sh
python -m mockdock --管理地址 http://127.0.0.1:8000 --设置全局场景 failure
curl -i http://127.0.0.1:8000/api/products
curl -i http://127.0.0.1:8000/api/products/product-001
curl -i 'http://127.0.0.1:8000/api/health?__scenario=failure' \
  -H 'X-Mockdock-Scenario: failure'
```

前两条请求均返回 HTTP 503、`Retry-After: 1` 和 `code: PRODUCT_SERVICE_UNAVAILABLE`。健康检查仍返回 HTTP 200 和 `{"status":"ok","service":"scenario-switch"}`，即使同时指定全局场景、查询参数和请求头也不受影响。这里的 HTTP 404 / 503 均为预期模拟结果，不表示服务启动失败。

**只覆盖单次请求，再恢复路由默认响应。** 全局场景仍为 `failure` 时，可以通过查询参数或请求头单独选择其他场景；同时提供两者时请求头优先：

```sh
curl -i 'http://127.0.0.1:8000/api/products?__scenario=success'
curl -i 'http://127.0.0.1:8000/api/products/product-001?__scenario=failure' \
  -H 'X-Mockdock-Scenario: empty'
curl -i http://127.0.0.1:8000/api/products
python -m mockdock --管理地址 http://127.0.0.1:8000 --清除全局场景
curl -i http://127.0.0.1:8000/api/products
curl -i http://127.0.0.1:8000/api/products/product-001
```

前两条请求分别返回 HTTP 200、`total: 2` 和 HTTP 404、`code: PRODUCT_NOT_FOUND`。第三条普通请求仍返回 HTTP 503，说明请求级选择未修改全局场景；清除全局场景后的最后两条请求重新使用各路由默认的 `success`，均返回 HTTP 200。

也可直接使用管理 API：`GET /_mockdock/scenario` 查看状态，`PUT /_mockdock/scenario` 设置全局场景，传 `null` 清除。以下命令依次查看、切到失败、恢复默认，不需要重新启动服务：

```sh
curl -i http://127.0.0.1:8000/_mockdock/scenario
curl -i -X PUT http://127.0.0.1:8000/_mockdock/scenario \
  -H 'Content-Type: application/json' -d '{"scenario":"failure"}'
curl -i -X PUT http://127.0.0.1:8000/_mockdock/scenario \
  -H 'Content-Type: application/json' -d '{"scenario":null}'
```

**在管理页面切换。** 打开服务地址后，在路由列表上方的“全局响应场景”区域使用“运行中的全局场景”下拉框；页面会显示“当前全局场景”，选择变化会立即影响后续真实请求。这里的全局选择器与路由详情中的“响应场景”选择器不同：后者只覆盖当前一次试请求，不改变全局状态。若另一终端刚用 CLI 或管理 API 修改了全局场景，点击“刷新场景”即可读取最新状态。

## 一键验证商品场景切换

在仓库根目录复制执行以下命令即可验证本节示例，无需先启动服务或另开终端：

```sh
python scripts/smoke_mockdock_scenario_switch.py
```

脚本会临时复制示例文档、自动选择端口并启动 Mockdock，使用管理 CLI 切换和清除全局场景，再发送真实 HTTP 请求检查默认响应、三个商品场景、健康检查保持不变、查询参数和请求头的单次覆盖（请求头优先），以及清除后恢复路由默认响应。脚本结束时自动关闭临时服务，不修改仓库中的示例文件。

浏览器切换、逐接口完整响应、脱敏截图、原有测试保留情况和工作流命令结果见[全局场景切换与回归核验](docs/验收记录/全局场景切换与回归核验.md)。

## 运行响应场景冒烟脚本

仓库提供会自动启动临时 Mock 服务并发送真实 HTTP 请求的冒烟脚本。它检查默认成功、空结果和业务错误场景，包括错误状态码和响应头。先按安装章节安装项目依赖，再运行：

```sh
python3 scripts/smoke_response_scenarios.py
```

脚本会使用临时 OpenAPI 文件和可用端口，结束时关闭它启动的服务，因此无需另开终端或预先启动 Mockdock。它也不会改写仓库中的 OpenAPI 示例文件。

## 功能概览

- 上传 OpenAPI 3.x JSON 或 YAML 文档，预览并编辑生成的路由、参数和响应示例；保存后可立即试请求或启动真实 Mock 接口。
- 读取 OpenAPI 3.x JSON 或 YAML 文档并提供真实 HTTP 接口。
- 使用 `x-mockdock-scenarios` 为每个 OpenAPI 操作配置场景名称、说明、状态码、响应头和响应体。
- 从 HAR 中选择带完整 JSON 或 UTF-8 文本响应体的记录，保存为本地模拟路由并立即生效，保留响应状态码、内容类型和正文。
- 粘贴 `curl` 请求，预览并提取 HTTP 方法、路径、查询参数、请求头和请求体，生成可继续编辑的 Mock 路由。
- 在管理页预览 HAR 接口、选择导入记录，并查看缺失响应体或不支持的记录原因；导入时不保留原始 HAR 副本。
- 按 HTTP 方法、路径和 HAR 记录中的查询参数匹配导入路由。
- 默认不保存 HAR 中的 `Cookie`、`Authorization` 和 `Set-Cookie` 请求或响应头。
- 在网页中浏览接口、切换场景、试请求并检查实际状态码和响应体。
- 将已保存的 Mock 路由导出为 Postman Collection v2.1，包含请求方法、路径、查询参数和请求体示例，并可选择附带响应示例。
- 将 Mock 路由导出为 OpenAPI 3.x JSON 文档：命令行读取指定输入文档，管理页读取当前运行服务中的路由，并保留参数、请求体、响应定义和响应场景。
- 在“请求日志”工作区按路由和响应状态筛选、查看、复制、一键重放或编辑并重放请求，也可将选中记录导出为 HAR；还可在路由详情按状态查看该路由的请求记录。重放会创建新记录并保留原记录，也可清空全部记录。
- 在路由详情为接口创建、编辑、启用或停用响应场景，设置固定延迟或随机延迟范围、状态码、响应头及 JSON 或文本正文，并选择默认场景；真实模拟请求和试请求都会等待，试请求会显示实际耗时。
- 在响应正文中插入路径参数、查询参数和 JSON 请求字段模板，网页提供变量插入及真实试请求预览。
- 按查询参数、请求头或 JSON 字段配置有序请求规则，直接选择已有响应变体；试请求结果会显示命中的规则和响应，也可重新发送请求验证。
- 按路由配置响应播放序列，直接用真实 Mock 请求演示处理中到成功的轮询状态变化，并可保持最后一步、循环播放或手动重置。
- 在路由上配置项目级键值状态的读取和更新，让创建、登录等请求影响后续查询；可在网页查看、手工修改或重置当前状态。
- 为一组路由创建临时 JSON 数据集合，使用示例记录初始化数据，并通过真实 HTTP 请求完成列表、单条读取、新增、修改和删除；可在网页查看记录并重置到初始数据。
- 在网页中编排多步接口流程，引用前一步响应字段并逐步查看请求与响应。
- 创建专属临时 Webhook 地址接收第三方 GET、POST 等真实回调；实时查看请求详情，并复制请求或生成 Mock 路由草稿。
- 在 Webhook 调试工作台编辑事件名、请求头和 JSON 载荷，向本地接收端发送、保存常用载荷并重发。
- 查看 Webhook 回调事件、请求和响应，并重放失败事件。
- 根据 OpenAPI 参数和请求体定义生成请求示例；支持路径、查询、请求头、Cookie 参数及请求体，可填入示例或复制 `curl` 请求。
- 在路由详情中根据当前路径、查询参数、请求头、请求体和响应场景生成 cURL、Python 与 JavaScript 调用代码，可复制各语言示例或下载为文本文件。
- 未配置具名场景的接口继续使用 OpenAPI 响应示例或 Schema 生成默认响应。

## 导入 OpenAPI 文件生成路由

网页导入适合需要先检查并修改路由的场景。启动 Mockdock 后，在页面顶部选择“导入 OpenAPI”，上传 OpenAPI 3 JSON、YAML 或 YML 文件，再点击“解析并预览”。预览会列出接口方法、路径、参数、请求示例和响应示例；可编辑方法、路径、摘要、状态码、参数 JSON 数组、请求体和响应示例 JSON。请求体的编辑标签会随媒体类型变化，支持 JSON、表单和纯文本内容。预览阶段不编辑响应头，保存后可在路由详情中继续配置响应头等选项。

相同 HTTP 方法和路径的路由不能重复导入。页面会提示与当前服务或本次导入中其他路由的冲突，并默认排除冲突项；修改方法或路径后，若冲突已消除，就可以选择该路由。保存时服务端也会再次校验重复项。点击“保存选中接口”后，新接口立即进入当前路由列表，可在“接口试跑”中发送请求。

网页导入的路由会保存在启动所用 OpenAPI 文件旁的状态文件中，文件名将原扩展名替换为 `.openapi-import.json`。例如，使用 `examples/openapi.yaml` 启动时，状态文件为 `examples/openapi.openapi-import.json`；下次用同一 OpenAPI 文件启动时会重新加载已保存的路由。若保存失败，页面会显示错误，本次导入不会生效；请根据提示检查状态文件所在目录的写权限和可用空间，再重试保存。遇到无法读取的文件或无效文档时，可按中文错误提示修正文档或重新选择文件，再解析并预览。

导入解析器读取 OpenAPI 3.x，支持文档内的本地 `$ref`（`#/...`）；不解析外部引用。JSON 可直接解析；YAML 解析依赖 PyYAML，安装项目依赖后即可使用。

可先用仓库中的 [OpenAPI 导入示例](examples/openapi-import.yaml) 演练网页流程：它包含带查询参数的图书列表 `GET /api/books` 和带 JSON 请求体的新增图书 `POST /api/books`，并提供请求及响应示例。

也可以从命令行直接用 OpenAPI 文件启动 Mock 服务：

```sh
python3 -m mockdock --导入-openapi examples/openapi.yaml --主机 127.0.0.1 --端口 8000
```

`--导入-openapi` 接受 OpenAPI JSON/YAML 文件路径，与 `--文档` / `--spec` 用法相同。命令启动后，文件中定义的路由即可通过真实 HTTP 请求调用；若要在网页中调整生成的接口并保存，请使用网页导入流程。

仓库中的 [OpenAPI 启动示例](examples/openapi.yaml) 可直接启动服务；也可以使用更精简的 [导入示例](examples/openapi-import.yaml)。启动后，可用以下真实 HTTP 请求验证 GET 和 POST 路由：

```sh
curl -i 'http://127.0.0.1:8000/api/books?q=百年孤独&page=1'
curl -i -X POST http://127.0.0.1:8000/api/books \
  -H 'Content-Type: application/json' \
  -d '{"title":"星际旅行","author":"林晓"}'
```

GET 请求会返回文档中的图书列表示例；POST 请求会返回创建图书的示例响应。上传文件无法读取或 OpenAPI 内容无效时，网页会显示中文错误提示，可根据提示修正文档后重新导入。

### OpenAPI 导入端到端冒烟

仓库提供一键实跑脚本，验证 CLI 启动、网页预览、GET/POST 请求和编辑后响应重放。安装项目依赖后，在仓库根目录运行：

```sh
python scripts/smoke_openapi_import.py
```

脚本会自动启动临时服务，检查管理页导入控件，并通过网页使用的预览与保存 API 导入 GET/POST 路由；它会修改 GET 的状态码和 JSON 正文后保存，再用真实 HTTP 请求验证 GET 返回编辑后的 HTTP 202 响应、POST 返回 HTTP 201 响应。这不是浏览器点击自动化。脚本结束后会关闭服务并清理临时文件，无需预先启动服务，也不会改写仓库示例。

也可单独运行覆盖文件解析、管理页预览、保存路由以及 GET/POST 请求响应的端到端冒烟用例：

```sh
python3 -m unittest tests/test_openapi_import_e2e_smoke.py -v
```

需要手工验证时，可在一个终端启动服务，在管理页导入 `examples/openapi-import.yaml`，保存 `GET /api/books` 和 `POST /api/books`，再在另一个终端执行上面的 `curl` 请求。服务会立即使用保存后的路由返回文档中的示例响应，路由详情可以继续编辑响应状态码、响应头和响应正文。

## 使用临时数据集合串联 CRUD 请求

临时数据集合适合演示前端常见的“列表—详情—新增—修改—删除”流程。启动 Mockdock 后，在页面顶部打开“数据集合”工作区创建集合，填写名称、集合路径和 ID 字段（默认为 `id`），并粘贴 JSON 数组作为初始记录。选择前端要调用的集合根路径，例如 `/api/books`；Mockdock 会将该路径用于列表和新增，并将 `/{记录ID}` 用于详情读取、修改和删除。初始记录用于重置，运行期间通过 HTTP 新增、修改和删除的记录只保存在当前进程中。

也可以通过管理 API 创建集合。以下示例为 `/api/books` 初始化两条图书记录：

```sh
curl -X POST http://127.0.0.1:8000/_mockdock/stateful-collections \
  -H 'Content-Type: application/json' \
  -d '{"name":"图书演示","base_path":"/api/books","id_field":"id","records":[{"id":"book-001","title":"百年孤独","author":"加西亚·马尔克斯"},{"id":"book-002","title":"小王子","author":"安托万·德·圣埃克苏佩里"}]}'
```

管理页面会显示集合记录，并提供重置操作。集合定义和初始记录会保存，服务重启后仍可使用；运行时 CRUD 修改重启后恢复为初始记录。需要查看或通过管理 API 重置时，可先获取集合 ID：

```sh
curl http://127.0.0.1:8000/_mockdock/stateful-collections
# 将下面 URL 中的 <集合ID> 替换为上一步返回的 id
curl -X POST 'http://127.0.0.1:8000/_mockdock/stateful-collections/<集合ID>/reset'
```

创建集合后，对同一路径发送真实 HTTP 请求。下面依次新增记录、查询列表和单条记录、修改、删除，再次查询已删除记录：

```sh
curl -i -X POST http://127.0.0.1:8000/api/books \
  -H 'Content-Type: application/json' \
  -d '{"title":"星际旅行","author":"林晓"}'
curl -i http://127.0.0.1:8000/api/books
curl -i http://127.0.0.1:8000/api/books/1
curl -i -X PATCH http://127.0.0.1:8000/api/books/1 \
  -H 'Content-Type: application/json' \
  -d '{"title":"星际旅行（修订版）"}'
curl -i -X DELETE http://127.0.0.1:8000/api/books/1
curl -i http://127.0.0.1:8000/api/books/1
```

集合会自动为未提供 ID 的新记录分配可用数字 ID。列表请求直接返回记录数组，单条读取、新增和修改请求直接返回记录对象；删除会返回被删除的记录，再次读取该 ID 会返回未找到响应。无需在 OpenAPI 文档中预先定义这些集合路由。若初始记录中已有 ID `1`，请将示例中的 `/1` 换成新增响应返回的 ID。列表也支持按查询参数精确筛选记录，例如 `GET /api/books?author=林晓`。

## 用项目状态串联真实接口

项目状态适合演示“创建后可查询”的简单前端流程。状态按项目共享，保存到 OpenAPI 文档旁的状态文件中，服务重启后仍会保留；它与响应变体和顺序播放相互独立。路由详情中的“业务状态读写”配置可让请求写入键值，并让后续响应读取这些值。网页顶部的“项目状态”页显示当前 JSON，可直接整包修改或一键清空。

用内置示例演练创建图书后查询：先按“安装与启动”运行 `examples/openapi.yaml`。在 `POST /api/books` 路由详情中配置写入：`demoBook.id` 的值为 `book-demo`，`demoBook.title` 的值为 `{{request.body.title}}`，`demoBook.author` 的值为 `{{request.body.author}}`。在 `GET /api/books/{bookId}` 的“业务状态读写”中，将这三个键分别映射到响应字段 `id`、`title` 和 `author`。每个读取只在状态键存在时覆盖响应示例字段；因此初始和清空后的查询仍返回 OpenAPI 中定义的示例图书。

保存配置后，通过真实 HTTP 请求走完流程：

```sh
curl -i -X POST http://127.0.0.1:8000/api/books \
  -H 'Content-Type: application/json' \
  -d '{"title":"星际旅行","author":"林晓"}'
curl -i http://127.0.0.1:8000/api/books/book-demo
curl -s http://127.0.0.1:8000/_mockdock/state
curl -i -X POST http://127.0.0.1:8000/_mockdock/state/reset
curl -i http://127.0.0.1:8000/api/books/book-demo
```

创建后查询响应会包含刚发送的书名和作者；状态接口可查看本次写入的键值。重置后再次查询会恢复 `examples/openapi.yaml` 中的 `book-001` 示例响应。也可以在管理页的“项目状态”中编辑值并保存；管理接口的 `GET /_mockdock/state` 返回 `{ "values": {...} }`，`PUT /_mockdock/state` 使用 `{ "values": {...} }` 整体替换状态，`POST /_mockdock/state/reset` 清空状态。重启服务后状态会从同目录文件重新载入。

## 演示订单状态轮询与连续响应

项目附带 [订单轮询 OpenAPI 示例](examples/order-polling.yaml) 和可运行的 [请求脚本](examples/poll-order.sh)。启动示例服务：

```sh
python3 -m mockdock --文档 examples/order-polling.yaml --主机 127.0.0.1 --端口 8000
```

示例已预先配置三个响应变体和路由级播放序列。在网页中打开 `GET /api/orders/{orderId}` 路由详情，可在“按顺序播放”面板查看和编辑这三个步骤：`queued`（排队）、`processing`（处理中）、`succeeded`（已完成），每步返回一次。普通请求严格按该路由收到的请求次数推进；同一路由的不同路径参数值共享进度，其他路由独立计数。面板会显示当前步骤、本步进度和累计请求次数。

连续响应播放按路由记录请求次数，并依次返回配置步骤中的响应变体；它不要求客户端传入场景名称，也不依赖请求正文。每个步骤可重复多次，结束后可选择保持最后一步或循环播放，也可随时重置进度。适合验证轮询状态变化、临时失败后重试、以及成功后保持稳定响应等客户端行为。

保持最后一步模式下，前四次真实请求依次返回排队、处理中、完成、完成；之后的请求继续返回最后一步。循环模式下，完成后下一次请求会回到排队。点击“重置播放进度”后，下一次请求从排队开始。可运行脚本验证保持末步、重置、循环和恢复保持末步：

```sh
./examples/poll-order.sh
```

脚本默认访问 `http://127.0.0.1:8000`，也可通过 `MOCKDOCK_URL` 指定服务地址。它会短暂切换此路由的结束方式以验证循环，并在结束前恢复为保持最后一步。按顺序播放是路由级演示序列，普通真实请求按请求次数推进步骤，并优先于“按请求参数匹配规则”；后者根据查询参数、请求头或 JSON 字段选择响应，不推进序列。请求显式指定 `X-Mockdock-Scenario`、`__scenario`、`X-Mockdock-Variant` 或变体查询参数时，会直接选择该响应，不推进顺序序列。两种配置在路由详情中分别管理。

### 演示失败后重试成功

**复制即跑：HTTP 503 → HTTP 503 → HTTP 200。** 先按[首次安装与启动](#首次安装与启动)安装项目依赖。重试示例由 [OpenAPI 文件](examples/retry-sequence.yaml) 中的响应场景和[顺序播放配置](examples/retry-sequence.response-variants.ordered-response-playback.json)组成。该样例只包含一个作业查询路由，配置为连续两次返回 503，再返回并保持 200。

**终端 1：启动服务。** 若已有服务占用 `8000` 端口，请先按 `Ctrl+C` 停止，再在仓库根目录运行以下命令，并保持此终端运行：

```sh
python -m mockdock --文档 examples/retry-sequence.yaml --主机 127.0.0.1 --端口 8000
```

服务启动时会读取示例中的默认配置：`GET /api/jobs/{jobId}` 连续两次返回 HTTP 503（`temporarily-unavailable`），随后返回 HTTP 200（`completed`），播放模式为 `hold`（保持最后一步）。失败步骤重复两次，成功步骤返回一次；之后的请求继续返回 HTTP 200。

**终端 2：重置并连续请求。** 在仓库根目录打开另一个终端，激活同一虚拟环境后复制执行。先重置进度，即使之前已在页面或命令行请求过此路由，也能从 HTTP 503 开始：

```sh
python -m mockdock --管理地址 http://127.0.0.1:8000 \
  --复位-顺序播放 'GET /api/jobs/{jobId}'
curl -i http://127.0.0.1:8000/api/jobs/job-482
curl -i http://127.0.0.1:8000/api/jobs/job-482
curl -i http://127.0.0.1:8000/api/jobs/job-482
curl -i http://127.0.0.1:8000/api/jobs/job-482
```

预期状态码依次为 HTTP 503、HTTP 503、HTTP 200、HTTP 200。前两次响应头包含 `Retry-After: 1`，正文中的 `error` 为 `JOB_SERVICE_UNAVAILABLE`；后两次正文中的 `status` 为 `completed`。末步会持续保持 HTTP 200。`curl -i` 会同时显示响应头和正文，方便核对状态码；本例中的 HTTP 503 是预期的可重试响应，不表示服务启动失败。

也可以在网页中配置、查看和重置播放进度。打开 <http://127.0.0.1:8000/>，进入 `GET /api/jobs/{jobId}` 路由详情的“按顺序播放”面板。要演示连续两次失败后成功，依次选择 `temporarily-unavailable` 并设重复次数为 `2`，再选择 `completed` 并设重复次数为 `1`，将结束方式设为“保持最后一步”，然后点击“保存顺序”。配置保存后，点击“重置播放进度”，再连续发送四次请求：

```sh
curl -i http://127.0.0.1:8000/api/jobs/job-482
curl -i http://127.0.0.1:8000/api/jobs/job-482
curl -i http://127.0.0.1:8000/api/jobs/job-482
curl -i http://127.0.0.1:8000/api/jobs/job-482
```

预期状态码依次为 HTTP 503、HTTP 503、HTTP 200、HTTP 200。前两次响应的 `error` 为 `JOB_SERVICE_UNAVAILABLE`，后两次响应的 `status` 为 `completed`。网页面板会显示当前步骤、本步已返回次数和累计请求次数；保存顺序会从第 1 步重新开始，重置播放进度也会让下一次真实请求从第 1 步开始。

CLI 可查看当前服务的所有顺序播放配置和进度，也可重置此路由：

```sh
python -m mockdock --管理地址 http://127.0.0.1:8000 --查看-顺序播放
python -m mockdock --管理地址 http://127.0.0.1:8000 \
  --复位-顺序播放 'GET /api/jobs/{jobId}'
```

按上面的网页设置把 `temporarily-unavailable` 的重复次数设为 `2` 后，下面的命令会先重置播放进度，再运行 Python 客户端，验证它读取 `Retry-After` 并在两次 HTTP 503 后重试成功，预期第三次收到 HTTP 200 和 `completed`：

```sh
python -m mockdock --管理地址 http://127.0.0.1:8000 \
  --复位-顺序播放 'GET /api/jobs/{jobId}'
python3 - <<'PY'
import time
from urllib.error import HTTPError
from urllib.request import urlopen

url = "http://127.0.0.1:8000/api/jobs/job-482"
for attempt in range(1, 4):
    try:
        with urlopen(url, timeout=5) as response:
            status = response.status
            body = response.read().decode("utf-8")
            retry_after = 0
    except HTTPError as error:
        status = error.code
        body = error.read().decode("utf-8")
        retry_after = int(error.headers.get("Retry-After", "0"))

    print(f"第 {attempt} 次请求：HTTP {status}，{body}")
    if status == 200:
        break
    if status != 503 or attempt == 3:
        raise SystemExit("请求失败，停止重试")
    time.sleep(retry_after)
PY
```

播放配置保存在示例文件旁的顺序播放配置文件中；服务启动时会重新加载配置，运行期间的进度不会持久保存。因此重启服务后会继续使用已保存的重复次数和结束方式，播放进度则从第一步重新开始。示例文件初始配置为两次 503、一次 200 并保持末步。

**重启演示。** 完成上面的四次请求后，在终端 1 按 `Ctrl+C` 停止服务，再从仓库根目录重新运行相同的启动命令。服务重新启动后，在终端 2 不执行复位命令，直接再次运行上面的四条 `curl`。响应会重新从 HTTP 503、HTTP 503 开始，随后返回并保持 HTTP 200，说明服务重启时重新读取已保存的播放配置并将进度复位到第一步。

### 自动验证连续响应

按上面的安装步骤安装项目依赖后，在仓库根目录运行：

```sh
python3 scripts/smoke_sequential_responses.py
```

脚本会使用临时 OpenAPI 文件和本地可用端口自动启动 Mockdock，无需另行启动服务。它会验证首个任务请求返回 HTTP 503、后续请求返回 HTTP 200、完成后保持末步响应，并检查不同路由的播放进度互不影响、重置后从首步重新开始，以及未配置序列时仍使用默认响应。脚本结束时会关闭临时服务并清理文件。

也可以运行包含浏览器管理页检查的完整响应序列冒烟。需要 Node.js，并在当前 Python 环境安装 Playwright 包；脚本会复用包内的 JavaScript 驱动，无需额外安装 Node.js 版 Playwright：

```sh
python -m pip install playwright
python scripts/smoke_response_sequence.py
```

当前环境已预装 Chromium。若当前环境尚未安装 Chromium，可运行 `python -m playwright install chromium` 下载浏览器。

要完整验证“网页配置两次失败、末步保持、重置后重放”，运行专用冒烟脚本。它会启动正式 Mockdock 服务，通过真实浏览器配置并保存响应步骤、查看进度、点击重置，再用真实 HTTP 请求核对两次 503、随后持续返回的 200、重置后的 503，以及另一条普通路由未受影响：

```sh
python scripts/smoke_mockdock_response_sequence.py
```

`mockdock/web.py` 是实际的管理页入口：它提供路由详情、顺序响应步骤配置与保存、真实请求发送、播放进度展示和“重置播放进度”按钮。CI 不直接把 `web.py` 当作独立命令运行，而是调用 `scripts/smoke_mockdock_response_sequence.py`；该脚本先启动正式 Mockdock，再让真实 Chromium 点击管理页中的配置、保存、发送和重置控件，最后用 Python HTTP 客户端再次核对服务端结果。因此，网页入口负责真实交互，CI 脚本负责可重复编排、断言和留存证据，两者不是两套模拟实现。

成功的 CI 步骤会把 `smoke-success.log`、`http-sequence.log`、`http-sequence.jsonl`、完整流程/步骤配置/请求进度/重置后截图、`openapi.yaml`、`mockdock.log`、浏览器 stdout/stderr 以及 `process-exit-results.txt` 上传为 `mockdock-response-sequence` artifact。日志会明确记录真实 HTTP 请求依次为 `503 → 503 → 200 → held 200`、真实浏览器点击重置后再次从首步返回 `503`，并记录付款路由独立推进及未配置健康路由仍返回默认响应；这些文件可直接用于核验入口接入和测试完整性。失败时已生成的截图、日志和 HTTP 证据也会保留。另可运行 `python scripts/smoke_retry_response_sequence.py` 验证服务重启后加载已保存配置并从首步开始播放。

## 查看与重放模拟请求

Mockdock 会记录近期真实请求，包括已匹配模拟路由的请求，以及路径相同但查询参数或 HTTP 方法不匹配的请求。每个运行中的服务最多保留最近 200 条；管理页面自身的轮询不会记入记录。

### 查看请求记录

打开管理页，点击顶部导航中的“请求日志”，可按路由和响应状态筛选记录；也可在路由详情中查看该路由的记录。展开一条记录可查看请求时间、方法、实际路径、查询参数、请求头、请求体、响应状态和服务端实际响应耗时（毫秒）；该耗时不是仅显示配置的延迟值，而是包含服务端处理和模拟等待，不含客户端网络传输耗时。如果有相关信息，还会显示命中的响应和顺序播放进度。点击“复制请求信息”可复制请求方法、路径、查询参数、请求头和请求体的 JSON。

### 一键重放历史请求

在“请求日志”或路由详情中展开一条有对应模拟接口的记录，点击“直接重放”即可将记录中的 HTTP 方法、实际路径、查询参数、请求头和请求体再次发送到模拟接口，无需先载入或编辑试请求。页面会显示本次响应的 HTTP 状态码和响应正文，并新增一条请求记录，原记录保持不变。此操作只重新发送请求，不会修改或保存路由配置；没有对应方法和路径的模拟接口时无法重放。

### 真实服务快速冒烟

在第一个终端启动仓库示例中的 Mockdock 服务：

```sh
python -m mockdock --文档 examples/openapi.yaml --主机 127.0.0.1 --端口 8000
```

在第二个终端发送真实 HTTP 请求并读取记录，确认最新记录包含 `GET /api/books` 和 `X-Client-Name`：

```sh
curl -i 'http://127.0.0.1:8000/api/books?q=request-replay-smoke&page=1' \
  -H 'X-Client-Name: request-replay-smoke'
curl -s 'http://127.0.0.1:8000/_mockdock/request-log'
```

浏览器打开 <http://127.0.0.1:8000/>，进入“请求日志”，展开这条最新记录并点击“直接重放”；核对页面的“直接重放响应”状态码和正文，并确认列表新增一条重放记录。自动化的精简真实 HTTP + Chromium 冒烟会启动正式 Mockdock CLI、发送源请求、点击页面重放，并断言响应正文、两条记录及源记录未变：

```sh
python scripts/smoke_mockdock_request_replay.py
```

### 对比两条请求记录

在“请求日志”中分别点击两条记录旁的“选择对比”，再点击“对比已选请求”，可并列查看两次响应的状态码和耗时，并检查响应正文的差异。如果其中一条记录已不存在，页面会提示记录缺失，无法完成比较。此操作只读取已有请求记录，不会重新发送请求，也不会新增、修改或清空请求历史。

### 本地发送两次请求并比较响应

以下命令以 macOS 或 Linux 为例。先在仓库根目录打开第一个终端，创建虚拟环境、安装项目并启动示例服务：

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e .
python -m mockdock --文档 examples/openapi.yaml --主机 127.0.0.1 --端口 8000
```

保持服务运行，再打开第二个终端，进入仓库根目录并启用同一个虚拟环境，发送两个不同的真实请求：

```sh
source .venv/bin/activate
curl -i 'http://127.0.0.1:8000/api/books?q=银河&page=2' \
  -H 'X-Client-Name: compare-demo'
curl -i -X POST 'http://127.0.0.1:8000/api/books' \
  -H 'Content-Type: application/json' \
  -H 'X-Client-Name: compare-demo' \
  --data-raw '{"title":"星际旅行","author":"林晓"}'
```

浏览器打开 <http://127.0.0.1:8000/>，点击顶部导航中的“请求日志”，找到刚才生成的两条记录，分别点击“选择对比”，然后点击“对比已选请求”。页面会并列展示两条记录的请求路径、响应状态码、响应耗时和响应正文差异。对比只读取已有请求记录，不会重新发送请求、增加新记录或修改请求历史。

### 导出选中请求为 HAR

在管理页顶部打开“请求日志”，逐条勾选要导出的记录，或点击“全选当前结果”选中当前路由和响应状态筛选下的记录。筛选后仍会保留已选记录；点击“清除导出选择”可取消全部选择。点击“导出 HAR”下载包含所选记录的 `.har` 文件。HAR 导出选择与响应对比选择相互独立，导出不会重新发送请求或修改请求历史。

HAR 文件会将敏感请求头和响应头、敏感查询参数，以及请求和响应正文中的敏感字段值替换为“[已脱敏]”，无法从导出文件还原。可在文本编辑器中检查文件，也可在 Chrome、Edge 或 Firefox 的开发者工具中打开 Network（网络）面板，从面板工具栏导入 HAR 文件，再查看请求和响应详情。

### 编辑并重放请求

在“请求日志”或路由详情中展开一条记录，可从请求历史载入并编辑方法、路径、查询参数 JSON、请求头 JSON、请求体及请求体类型（无请求体、JSON 或文本），再点击“编辑后重放”，将修改后的请求发送到模拟接口。页面会并列显示原始响应和重放响应；每次重放都会创建一条新的请求记录，源记录保持不变。

请求头、查询参数以及 JSON 或文本请求体中的敏感字段会显示为“[已脱敏]”，脱敏值无法还原。如果原请求体无法安全重放，编辑器会提示填写新的文本或 JSON 请求体。

### 复制 cURL 请求

展开记录后点击“复制 cURL”，可将命令复制到剪贴板。命令使用当前 Mockdock 服务地址，以及记录中的请求方法、实际路径、查询参数、请求头和可见请求体；复制操作不会发送请求。若记录包含脱敏值，按钮会标明“含脱敏”，命令中的占位值无法还原原始凭据。执行前请替换占位值或移除相应参数、请求头，并检查命令内容。原始非 JSON 请求体若已隐藏，命令不会包含它。

### 从请求记录创建模拟规则

展开一条有对应接口定义和响应快照的记录，点击“保存为模拟规则”。Mockdock 会根据这次请求的查询参数、请求头和 JSON 正文生成匹配条件，并将该记录的响应快照复制为此路由的新响应变体。敏感字段不会用于生成条件。页面随后打开对应路由的“请求响应规则”面板，可修改规则名称、启用状态、条件和返回响应。

新建的规则会立即加入该路由。若继续修改规则条件或响应，点击“保存规则”使修改生效。规则只作用于对应路由，可在面板中调整顺序或删除；调整和删除后也需点击“保存规则”。

### 记录保留与管理接口

记录仅保存在当前进程中，重启服务后会清空。点击“清空记录”可删除当前进程中的全部请求记录。脚本也可通过管理接口读取、导出或清空记录：`GET /_mockdock/request-log` 按时间倒序返回 `{ "requests": [...] }`；`POST /_mockdock/request-log/export` 接收 `{ "ids": [1, 2] }` 并返回所选记录组成的 HAR 1.2 文档；`DELETE /_mockdock/request-log` 清空记录。每条记录包含 `id`、`timestamp`、`method`、`path`、`route`、`query`、`headers` 和 `body`，以及可用的响应信息（如 `status`）。

启动默认示例服务后，可用 curl 发送带查询参数、自定义请求头和 JSON 正文的真实请求：

```sh
curl 'http://127.0.0.1:8000/api/books?q=银河&page=2' \
  -H 'X-Client-Name: request-journal-smoke'
curl 'http://127.0.0.1:8000/api/books?source=journal-smoke' \
  -H 'Content-Type: application/json' \
  -H 'X-Client-Name: request-journal-smoke' \
  -H 'Authorization: Bearer example-token' \
  --data-raw '{"title":"星际旅行","author":"林晓"}'
```

回到管理页“请求日志”核对两条记录，展开第二条记录并修改请求体，再点击“编辑后重放”；检查原始响应与重放响应的对比，并确认列表中新增了记录而原记录仍保留。浏览器端到端冒烟也可验证请求记录、试请求、脱敏和清空。

也可展开记录点击“复制 cURL”，把命令粘贴到终端并在本地示例服务运行，以复现该请求。复制不会发送请求；识别出的敏感值会默认脱敏，运行前先复核命令，将“[已脱敏]”占位值替换为仅供本地测试的值或移除对应字段，勿粘贴真实凭据。

```sh
node tests/browser/request-log-e2e-smoke.cjs
```

该浏览器端到端测试需要 `tests/browser` 中的 Playwright 依赖，当前环境已预装 Chromium。首次配置可在该目录运行 `npm ci`。也可运行独立的 Python HTTP 冒烟测试；它会启动临时 Mockdock 服务并验证管理页、真实请求记录及清空接口，无需预先启动服务：

```sh
python3 scripts/smoke_request_history.py
```

管理接口也可单独检查记录：

```sh
curl -s http://127.0.0.1:8000/_mockdock/request-log
curl -s -X DELETE http://127.0.0.1:8000/_mockdock/request-log
```

也可以运行独立的真实 HTTP 与浏览器端到端冒烟脚本，一键启动临时服务，并验证管理页、请求记录和直接重放：

```sh
python scripts/smoke_mockdock_request_replay.py
```

脚本会检查源记录和重放记录均保留查询参数，确认原记录保持不变、重放生成新记录，并验证重放响应内容；结束时会关闭服务并清理临时文件。

## 对比两个 OpenAPI 版本

启动 Mockdock 并打开管理页，在顶部选择“版本对比”，分别选择旧版和新版 OpenAPI JSON/YAML 文件并开始比较。页面会汇总新增、删除和变更的接口，并显示操作参数、请求体及响应结构的差异。可按接口或变更类型筛选结果，选择接口跳转到对应详情，也可下载 JSON 差异报告供发布前评审。

例如，可以复制 [examples/openapi.yaml](examples/openapi.yaml) 并修改接口、参数或响应定义，再将原文件和修改后的文件作为两个版本导入。比较只读取上传的文档，不会替换当前模拟服务使用的 OpenAPI 文件。

## 运行接口验收用例

验收用例可以对正在运行的 HTTP 服务发送请求，并核对响应状态码和正文。先启动待测服务，例如使用仓库内的默认 OpenAPI 示例：

```sh
python3 -m mockdock --文档 examples/openapi.yaml --端口 8000
```

打开 Mockdock 管理页的“验收用例”工作区，编辑用例 JSON 后保存并运行。用例保存在当前 OpenAPI 文件旁的 `.acceptance-cases.json` 文件中；也可以将用例保存为独立 JSON 文件，从命令行运行：

```sh
python -m mockdock \
  --运行验收用例 examples/acceptance-cases.json \
  --目标地址 http://127.0.0.1:8000
```

文件内容是 JSON 数组。每个用例需要有非空 `name`、`request` 和 `expected`；请求的 `method`、`path` 必填，`query`、`headers` 和 `body` 可选。提供 `body` 时会按 JSON 编码发送；若未指定 `Content-Type`，会自动使用 `application/json`。期望响应需要指定 100–599 的整数 `status`，`body` 可选；省略正文时只比较状态码。例如：

```json
[
  {
    "name": "查询资料",
    "request": {
      "method": "GET",
      "path": "/api/profile",
      "query": {"includeDetails": "true"},
      "headers": {"X-Test-Client": "acceptance"}
    },
    "expected": {
      "status": 200,
      "body": {"id": 7}
    }
  }
]
```

正文中的对象按递归子集比较：期望对象列出的键和值都必须匹配，实际响应可以包含额外键；数组和标量则要求完全一致。响应头会记录在报告中，但不会参与比较。仓库示例 [examples/acceptance-cases.json](examples/acceptance-cases.json) 包含一个通过用例和一个故意设置为不匹配的用例；它用于演示差异报告，原样运行时命令会以状态码 `1` 退出。修正预期值后，所有用例通过时退出码为 `0`，适合接入 CI。

报告会汇总整体 `passed` 状态，并为每条用例列出实际请求、响应和 `differences`。差异包含 JSON 路径以及期望值、实际值，例如 `$.status` 和 `$.body.name`。可运行独立冒烟脚本验证管理页、保存接口和 CLI 的通过/失败报告：

```sh
python scripts/smoke_acceptance_cases.py
```

## 从浏览器 HAR 导入接口

首次验证时，在仓库根目录安装项目并启动本地服务；保持该终端运行：

```sh
python3 -m pip install -e .
python3 -m mockdock --文档 examples/openapi.yaml --主机 127.0.0.1 --端口 8000
```

1. 在浏览器开发者工具的「网络」面板中访问要模拟的页面，并触发所需接口。确认目标请求有响应内容。
2. 在网络请求列表中导出 HAR，并选择包含响应内容的导出选项。Chrome 和 Edge 可在列表上打开菜单并选择「将所有内容另存为 HAR（已清理）」；其他浏览器也可使用对应的 HAR 导出功能。
3. 打开 <http://127.0.0.1:8000/>，点击顶部「导入 HAR」，拖入文件或选择 HAR 文件，再点击「读取并预览」。页面会展示方法、路径、查询参数、状态码、内容类型和响应正文预览。缺少响应正文、Base64 编码的响应正文无法按 UTF-8 解码或 HTTP 方法不受支持的记录会列明原因，且不能勾选导入。
4. 勾选需要回放的记录并点击「生成并保存路由」。导入会保留响应状态码、内容类型和正文，生成的路由可继续使用现有编辑功能。路由保存在当前 OpenAPI 文件旁的 Mockdock HAR 状态文件中，并在当前服务中立即生效；重启服务后会自动加载。
5. 将客户端请求的主机和端口改为 Mockdock 地址，然后使用相同的方法、路径和查询参数请求。HAR 路由按 HTTP 方法、路径及查询参数精确匹配；管理页也会显示导入路由的匹配参数。

### 用仓库示例验证本地 HTTP 回放

无需先从浏览器导出文件，可用仓库中不含个人数据的 [examples/browser-export.har](examples/browser-export.har) 验证完整流程：在上面启动的管理页选择该文件，点击「读取并预览」，勾选 `GET /api/catalog?category=fiction&limit=1`，再点击「生成并保存路由」。随后在另一个终端发送真实 HTTP 请求：

```sh
curl -i 'http://127.0.0.1:8000/api/catalog?category=fiction&limit=1'
```

预期收到 HTTP 200、`Content-Type: application/json; charset=utf-8`，响应正文为：

```json
{"items":[{"sku":"book-001","title":"示例短篇集"}],"count":1}
```

查询参数需与导入记录一致；例如省略 `limit=1` 或改用其他值都不会匹配这条 HAR 路由。使用 `examples/openapi.yaml` 启动服务时，导入路由状态保存在 `examples/openapi.yaml.mockdock-har.json`，下次使用同一文档启动时会重新加载。

使用真实 HAR 文件时，若其中有 `GET /api/catalog?category=books&limit=2`，也可向本地 Mockdock 服务请求：

```sh
curl 'http://127.0.0.1:8000/api/catalog?category=books&limit=2'
```

默认不会导入 `Cookie`、`Authorization`、`Set-Cookie` 等凭据头，也不会另存上传的原始 HAR 文件。真实浏览器导出的 HAR 仍应按上述步骤从开发者工具导出。

## 从 curl 创建 Mock 路由

在 Mockdock 管理页打开路由创建入口，选择“从 curl 导入”，粘贴文档或终端中的 `curl` 命令并查看解析预览。确认方法、路径、查询参数、请求头和请求体后创建路由。创建后仍可编辑接口定义，并在路由详情中配置响应场景。保存的路由会立即接入当前模拟服务。

例如，粘贴下面的命令后，预览会显示 `POST` 方法、`/v1/orders` 路径、查询参数、两个请求头和 JSON 请求体：

```sh
curl 'https://api.example.test/v1/orders?source=docs&dryRun=true' \
  -H 'Content-Type: application/json' \
  -H 'X-Client: mockdock-guide' \
  --data-raw '{"sku":"book-1","quantity":2}'
```

保存后，将原命令中的主机地址改为 Mockdock 地址，并使用同一方法、路径和请求数据即可调用生成的接口：

```sh
curl 'http://127.0.0.1:8000/v1/orders?source=docs&dryRun=true' \
  -H 'Content-Type: application/json' \
  -H 'X-Client: mockdock-guide' \
  --data-raw '{"sku":"book-1","quantity":2}'
```

## 分享接口说明页与试调用

启动 Mockdock 后访问 `http://127.0.0.1:8000/docs`，即可打开独立的只读接口目录。目录从当前运行服务的 Mock 路由生成，每项接口展示请求方法、路径、参数示例和可用响应说明，不需要进入管理页。

例如，使用默认示例启动服务后，在 `/docs` 找到 `GET /api/books` 并点击“发送真实请求”，页面会直接向当前 Mock 服务发送请求并展示实际状态码、响应头和响应体。也可在 `POST /api/books` 卡片中编辑 JSON 请求体并发送。点击对应接口的“查看请求日志”，可展开检查服务实际收到的查询参数、请求头和请求体。

真实端到端冒烟会启动 Mock 服务并通过浏览器分别发送 GET 和 POST，核对实际响应及页面内请求日志。当前环境已预装 Chromium，在 `tests/browser` 安装 Node.js 依赖后可运行：

```sh
cd tests/browser
npm ci
npm run smoke
```

把 `/docs` 页面地址分享给前端、产品或测试同事，他们无需进入 Mockdock 管理页，就能查看接口并试调当前运行的 Mock 服务。团队成员访问时，请使用他们能够连接到的服务地址。

也可以分享单个接口的试调用页面。在管理页选择一条真实 Mock 路由，打开路由详情并点击“分享试调用页面”，即可打开该路由专属的浏览器调用页。页面会预填路由方法、路径以及已有请求示例中的查询参数、请求头和请求体；可按需修改后点击“发送请求”，直接调用当前 Mock 服务。响应区域会显示实际状态码、响应头和响应体，也可复制对应的 `curl` 命令用于终端复现。

将浏览器地址栏中的分享链接发给前端或测试同事，他们打开后就能填写请求并试调该 Mock，无需先熟悉 Mockdock 的路由配置。

## 导出 Postman 集合

路由配置完成后，可从路由列表点击“导出 Postman 集合”导出全部已保存路由，也可在接口详情导出当前接口。填写集合名称和 Mock 服务环境地址，并选择是否包含响应示例；列表页默认使用“Mockdock 接口集合”和当前网页地址，详情页默认使用当前接口名称和当前服务地址。导出的每个请求都包含 HTTP 方法、路径、查询参数和请求体示例；启用响应示例后，还会带上可用的响应状态码和正文。环境地址会与路由路径组合成请求 URL。

点击“下载 Postman 集合”保存 JSON，在 Postman 中选择“导入”并打开该文件，然后选择集合中的请求点击“发送”，即可调用正在运行的 Mock 服务。如需交给其他人使用，导出时请填写他们能够访问的 Mock 服务地址。

也可以在命令行直接导出 OpenAPI 文件中的路由：

```sh
mockdock --文档 examples/openapi.yaml \
  --导出-postman postman-collection.json \
  --集合名称 "Mockdock 示例接口" \
  --环境地址 http://127.0.0.1:8000
```

命令默认保留响应示例；若只需要请求定义，可追加 `--不含响应示例`。`--环境地址` 会写入每个请求的 URL，导出文件可直接导入 Postman。将输出路径设为 `-` 可把 JSON 输出到终端；省略集合名称时使用 OpenAPI 文件名。命令行读取指定 OpenAPI 文件中的路由；在网页导出时则可包含当前服务中保存的 Mock 路由。

## 导出 OpenAPI 文档

完成路由配置后，可以把 Mock 路由重新生成 OpenAPI 3.x JSON。导出文档包含接口方法、路径、请求参数、请求体、状态码、响应头和响应示例；已配置的响应场景也会作为可用响应变体保留，便于前端、测试或其他工具继续使用接口契约。

命令行和管理页的输入来源不同：命令行重新读取 `--文档` 指定的 OpenAPI JSON/YAML 文件，适合在脚本或 CI 中导出；管理页读取当前已经启动的 Mock 服务，适合把网页导入、HAR 或 `curl` 生成并编辑后的路由导出。

### 命令行导出

安装项目后，使用 `--文档`（英文别名 `--spec`）指定输入 OpenAPI JSON/YAML 文件，使用 `--导出-openapi`（英文别名 `--export-openapi`）指定输出文件。命令只读取路由、写出文档后退出，不会启动 Mock 服务；安装后的 `mockdock` 命令也可以替换下面的 `python3 -m mockdock`。

```sh
python3 -m mockdock --文档 examples/openapi.yaml \
  --导出-openapi exported-openapi.json \
  --标题 "Mockdock 示例接口" \
  --版本 "1.0.0"
```

`--标题`/`--title`（也支持 `--openapi-title`）和 `--版本`/`--version`（也支持 `--openapi-version`）可覆盖导出文档的 `info.title` 与 `info.version`。不指定时沿用输入文档中的值；输入文档缺少这些字段时分别使用 `Mockdock API` 和 `1.0.0`。

输出路径设为 `-` 时只把 JSON 写到标准输出，可直接保存或交给其他命令：

```sh
python3 -m mockdock --spec examples/openapi.yaml --export-openapi - > exported-openapi.json
```

输入文档无法读取、没有可导出的路由或输出文件不可写时，命令会显示中文错误并以失败状态退出。若路由没有响应示例，导出仍会生成可继续编辑的空响应定义，并在标准错误中显示中文提示；终端输出模式下，标准输出仍只有可直接解析的 JSON。`--导出-postman` 与 `--导出-openapi` 不能同时使用；需要两种格式时请分别执行两次命令。

### 管理页下载

按“安装与启动”启动 Mockdock 后，打开管理页，在路由列表的导出操作中点击“导出 OpenAPI 文档”。页面会请求 `POST /_mockdock/openapi-export`，将当前服务中保存的路由生成 OpenAPI JSON 并下载到本地；管理页中的标题和版本使用当前文档元数据，没有值时同样回退到 `Mockdock API` 和 `1.0.0`。

也可以直接调用管理 API 保存导出结果。请求体可选，用于覆盖导出文档的标题和版本：

```sh
curl -fsS -X POST http://127.0.0.1:8000/_mockdock/openapi-export \
  -H 'Content-Type: application/json' \
  -d '{"title":"Mockdock 示例接口","version":"1.0.0"}' \
  | jq -e '.document' > mockdock-openapi.json
```

此接口返回包含 `document` 和可选 `warnings` 的 JSON 对象；上例使用 `jq` 提取真正的 OpenAPI 文档，因此需要先安装 `jq`。若要查看缺少响应示例等导出提示，可先直接查看 API 的完整 JSON 响应。

没有可导出的路由、标题为空或请求参数无效时，管理页和管理 API 都会显示中文错误提示。路由缺少响应示例时仍可下载文档，页面会在下载后显示中文提示，提醒补齐响应示例。

### 在 Mockdock 实例间交接路由

要把当前服务中的路由交给另一台机器或另一个 Mockdock 实例，请在发送方管理页点击“导出 OpenAPI 文档”，将下载的 JSON 文件放到双方可访问的位置（例如共享目录），再由接收方任选一种方式使用：

- 直接用导出的文档启动服务：`python3 -m mockdock --文档 shared-api.json --主机 127.0.0.1 --端口 8000`。先将文件放到接收方的工作目录，或在命令中填写文件的完整路径；服务启动后，文件中的路由即可调用。
- 导入到已启动服务：在接收方管理页选择“导入 OpenAPI”，上传 `shared-api.json`，点击“解析并预览”，再点击“保存选中接口”。页面会显示已保存的路由数量；与接收方已有路由冲突的相同 HTTP 方法和路径默认不会导入，可先调整路径或方法再保存。

Postman 集合导出用于在 Postman 中发送请求；要在另一 Mockdock 实例中创建路由，请交接 OpenAPI 文档。

### 一键验证导出

仓库提供端到端冒烟脚本。它会通过 CLI 临时启动 Mock 服务，检查管理 API 导出、管理页导出入口，以及导出文档的 `openapi`/`info`/`paths`/响应定义和 JSON 响应示例；同时验证无路由、空标题和未知路由选择的中文错误提示，以及缺少响应示例时的中文警告。脚本结束后会自动关闭临时服务：

```sh
python3 scripts/smoke_openapi_export.py
```

## 在路由详情管理响应场景

在仓库根目录安装并启动示例服务，然后打开管理页：

```sh
python3 -m pip install -e .
python3 -m mockdock --文档 examples/openapi.yaml --主机 127.0.0.1 --端口 8000
```

### 运行固定延迟场景示例

仓库还提供独立的 [慢响应 OpenAPI 示例](examples/delay_scenarios/delay-scenarios.yaml) 和对应的[场景延迟配置](examples/delay_scenarios/delay-scenarios.response-variants.json)。首次安装项目后，在仓库根目录运行以下命令；服务启动时会自动读取文档旁的延迟配置：

```sh
python3 -m mockdock --文档 examples/delay_scenarios/delay-scenarios.yaml --主机 127.0.0.1 --端口 8000
```

该示例只有 `GET /api/report` 一个路由，默认使用约 1.2 秒的 `slow` 场景；下面的真实 HTTP 请求显式选择约 3 秒的 `very-slow` 场景：

```sh
curl -i -w '\n端到端总耗时：%{time_total} 秒\n' \
  'http://127.0.0.1:8000/api/report?__scenario=very-slow'
```

将场景改为 `instant` 可作为无额外场景延迟的对照。也可在另一个终端运行 [curl 示例脚本](examples/delay_scenarios/curl-examples.sh)，依次请求默认场景和全部三个场景：`bash examples/delay_scenarios/curl-examples.sh`。`curl` 显示的是端到端耗时，除配置的延迟外还包含服务处理和网络传输开销。

在左侧选择一个 OpenAPI 接口，在详情页的“响应场景”区域添加和管理场景。场景可设置名称、HTTP 状态码、响应头、延迟方式以及 JSON 或文本响应正文；可编辑场景、启用或停用场景，并选择该路由的默认场景。更改会立即保存到 OpenAPI 文档旁的 `*.response-variants.json` 状态文件，服务重启后仍然生效。

启动时可用 `--场景` 选择全局默认响应场景，运行中的全局场景也可通过管理 CLI、管理 API 或管理页面切换；但没有用于设置路由级或场景响应延迟的 CLI 参数。OpenAPI 中的 `x-mockdock-scenarios` 可初始化响应场景，但不支持配置延迟（初始延迟为 0 毫秒）；场景延迟可用网页编辑器或 `/_mockdock/response-variants` 管理 API 设置。路由级固定延迟可用下方的网页面板或 `/_mockdock/route-delays` 管理 API 设置。用 `curl` 既可调用管理 API 配置延迟，也可请求真实 Mock 路由验证效果；单独请求 Mock 路由不会更改延迟。

固定延迟填写整数毫秒数，范围为 0 到 120000；随机延迟填写最小值和最大值（同为 0 到 120000，且最小值不能大于最大值），每次请求都会在这个闭区间内随机选择毫秒数。例如设置 300 到 900 毫秒，可复现耗时不同的慢请求。配置保存后立即生效，真实模拟请求和管理页“试请求”都会等待响应场景配置的延迟；试请求还会应用该路由的固定延迟。正文类型选 JSON 时填写合法 JSON，选文本时填写普通文本，文本响应的默认类型为 `text/plain; charset=utf-8`。已有的 `x-mockdock-scenarios` 会作为初始场景，因此无需迁移已有 OpenAPI 配置。没有具名场景的路由也可以直接在详情页新增场景。

未设置延迟的路由或场景默认延迟为 0 毫秒，不受其他场景的延迟配置影响。条件规则命中后，也会按规则所选场景的延迟配置等待并返回响应。

路由级“固定响应延迟”与本节“响应场景”中的固定或随机延迟是两项独立配置；前者不依赖场景，也不需要 `X-Mockdock-Scenario`。在路由详情的“固定响应延迟”面板填写 `0–120000` 之间的整数毫秒数并点击“保存延迟”，保存后立即生效。也可通过管理 API 设置；例如，为 `GET /users` 增加 1500 毫秒延迟：

```sh
curl -i -X POST http://127.0.0.1:8000/_mockdock/route-delays \
  -H 'Content-Type: application/json' \
  -d '{"route_id":"GET /users","latency_ms":1500}'
```

然后请求真实 Mock 路由验证延迟。要模拟 1 秒客户端超时，下面的请求会在 Mockdock 返回前超时（`curl` 退出码为 28）：

```sh
curl -i --max-time 1 http://127.0.0.1:8000/users
```

要恢复路由原有行为，请在同一面板点击“清除延迟”；这只清除路由级延迟，不会更改响应场景的延迟配置。

管理页路由详情的“响应场景”列表会显示各场景的固定延迟或随机范围，“默认场景”下拉框显示当前选中的场景。也可通过管理 API 查看所有路由的当前配置：

```sh
curl -sS http://127.0.0.1:8000/_mockdock/response-variants \
  | jq '.routes[] | select(.id == "GET /users") | {selected, variants: [.variants[] | {id, name, latency_ms, latency_mode, latency_min_ms, latency_max_ms}]}'
```

`selected` 是该路由当前选中的场景 ID，`variants` 中的字段包含每个场景的延迟配置。若要预览一次试请求，可调用 `POST /_mockdock/try`；返回的 `latency_ms` 是本次选中场景实际等待的毫秒数，不包含路由级固定延迟；`elapsed_ms` 是服务端处理试请求并等待后的总耗时，包含场景延迟和路由级固定延迟：

```sh
curl -sS -X POST http://127.0.0.1:8000/_mockdock/try \
  -H 'Content-Type: application/json' \
  -d '{"method":"GET","path":"/users","scenario":"random-slow"}' \
  | jq '{scenario_id, latency_ms, elapsed_ms}'
```

场景也可通过管理 API 设置。固定延迟继续使用 `latency_ms`；随机延迟使用 `latency_mode`、`latency_min_ms` 和 `latency_max_ms`。下面为 `GET /users` 新增一个随机慢响应场景：

```sh
curl -i -X POST http://127.0.0.1:8000/_mockdock/response-variants \
  -H 'Content-Type: application/json' \
  -d '{"route_id":"GET /users","variant":{"id":"random-slow","name":"随机慢响应","status":200,"latency_mode":"random","latency_min_ms":300,"latency_max_ms":900,"enabled":true,"body":{"items":[{"id":101,"name":"林晓"}]}}}'
```

保存后，可在路由详情的“试请求”中选择该场景并发送请求；页面会展示本次实际请求耗时。也可以直接调用真实 Mock 接口，并用 `curl` 查看端到端耗时：

```sh
curl -i -w '\n总耗时：%{time_total} 秒\n' \
  -H 'X-Mockdock-Scenario: random-slow' http://127.0.0.1:8000/users
```

真实 HTTP 请求会等待所选场景延迟与路由级固定延迟；`curl` 的端到端耗时还包含 HTTP 服务处理和传输开销。真实路由响应还会带有 `X-Mockdock-Response-Time-Ms`，用于查看服务端记录的本次响应时间。若场景使用随机延迟，其实际等待值会落在所设闭区间内。

也可在仓库根目录运行响应延迟专项冒烟脚本，验证通过管理接口保存延迟配置、真实请求的实际耗时、条件规则命中场景后的延迟，以及未设置延迟的路由保持无额外等待：

```sh
python3 scripts/smoke_response_latency.py
```

也可运行故障响应端到端冒烟脚本。脚本会启动临时本地服务，通过真实 HTTP 请求验证指定路由返回配置的 503 状态码、JSON 正文和延迟，同时确认另一条未配置故障的路由保持原状态、正文、场景和响应时间；结束后会恢复原场景并清理临时配置：

```sh
python3 scripts/smoke_latency_fault_scenarios.py
```

验证客户端超时：将场景延迟设得长于客户端配置的请求超时（例如延迟 1500 毫秒、客户端超时 1000 毫秒），再由该客户端直接请求本地 Mock 接口，客户端会在响应到达前超时。Mockdock 不会自动把延迟转换成 408 或 504；服务端仍会按设置等待并尝试发送响应。如果只想观察等待时间，可在“试请求”中选择该场景，界面会显示实际耗时。要验证收到错误状态后的重试，可另建 503 场景并配置相应的客户端策略。

保存场景后，配置会立即作用于本地模拟服务。要用脚本创建或切换默认场景，也可调用管理接口；下面为 `GET /users` 新增一个 503 文本错误场景，并将其设为默认场景：

```sh
curl -i -X POST http://127.0.0.1:8000/_mockdock/response-variants \
  -H 'Content-Type: application/json' \
  -d '{"route_id":"GET /users","variant":{"id":"upstream-error","name":"上游故障","status":503,"latency_ms":0,"enabled":true,"headers":{"Retry-After":"2"},"body_type":"text","body":"暂时无法连接上游服务"}}'
curl -i -X PUT http://127.0.0.1:8000/_mockdock/response-variants/selected \
  -H 'Content-Type: application/json' \
  -d '{"route_id":"GET /users","variant_id":"upstream-error"}'
curl -i http://127.0.0.1:8000/users
```

第一个请求创建场景，第二个请求更改该路由的默认响应；最后一个业务请求会真实返回状态码 503、`Retry-After: 2` 和文本正文。管理接口配置与网页编辑结果使用同一份本地状态文件。

例如，将默认场景设为“正常”后，普通请求使用该场景。也可以在单次请求中选“慢响应”或“业务错误”，并检查实际耗时、状态码和正文：

```sh
curl -i -w '\n耗时：%{time_total} 秒\n' http://127.0.0.1:8000/users
curl -i -w '\n耗时：%{time_total} 秒\n' -H 'X-Mockdock-Scenario: slow' http://127.0.0.1:8000/users
curl -i -H 'X-Mockdock-Scenario: business-error' http://127.0.0.1:8000/users
```

也可以通过查询参数为单次请求临时指定场景：

```sh
curl -i 'http://127.0.0.1:8000/users?__scenario=business-error'
```

单次请求可用 `X-Mockdock-Scenario` 或 `__scenario` 选择场景；响应会包含 `X-Mockdock-Scenario-Id` 和 `X-Mockdock-Scenario-Name`，用于确认实际命中的场景。请求指定的场景优先于路由默认场景，不会更改已保存的默认选择。若指定的场景已停用，则使用路由当前启用的默认场景。旧的响应变体入口 `X-Mockdock-Variant` 和 `__mockdock_variant` 继续可用。

在网页“试请求”中，场景选项会列出场景名称、状态码和延迟；选择后可查看预期状态，发送后则显示实际命中的场景、状态码、响应正文和耗时。要恢复默认验证，可在试请求中选择当前路由的默认场景；真实 HTTP 请求则移除 `X-Mockdock-Scenario` 或 `__scenario` 覆盖，让服务自动使用路由默认场景。若要更改持久的默认值，请在路由详情“响应场景”区域的“默认场景”下拉框中选择；变更会立即保存并生效。

## 从路由详情生成调用代码

在管理页选择接口后，可在“试请求”中填写路径参数、查询参数、请求头和请求体，并在“响应场景”中选择要验证的场景。下方代码示例会按当前表单内容生成 cURL、Python 和 JavaScript 请求；切换接口或场景、修改请求值后，示例会同步更新。各语言示例可分别点击“复制 cURL”“复制 Python”或“复制 JavaScript”，也可点击“下载示例”保存为文本文件。

cURL 示例可直接粘贴到终端执行。Python 示例使用标准库 `urllib`，无需安装额外 Python 包；将复制的代码保存为 `request.py` 后运行：

```sh
python3 request.py
```

JavaScript 示例可保存为 `request.js`，并用 Node.js 运行：

```sh
node request.js
```

例如，启动本地示例服务后，在 `GET /users` 的“试请求”中选择 `empty` 场景，生成的请求会带上本地服务地址和 `__scenario=empty`。cURL 可直接发送：

```sh
curl -i 'http://127.0.0.1:8000/users?__scenario=empty'
```

响应状态码和正文对应所选场景。若将 Mock 服务部署在其他主机或端口，请在生成调用代码前通过对应服务地址打开管理页。

## 在 Mock 响应中引用请求参数

如尚未创建 `POST /users/{name}`，可在管理页的路由创建入口选择“从 curl 导入”，粘贴以下命令，确认预览并创建路由：

```sh
curl -X POST 'https://api.example.test/users/{name}?role=editor' \
  -H 'Content-Type: application/json' \
  -d '{"profile":{"displayName":"晓晓"}}'
```

在管理页选择路由后，打开详情中的“响应模板”面板。模板正文可设为 JSON 或普通文本，点击变量按钮即可插入路径参数、查询参数和 JSON 请求体字段。JSON 字段可以用点号访问嵌套值：

```json
{
  "user": {
    "name": "{{path.name}}",
    "role": "{{query.role}}",
    "profile": "{{json.profile.displayName}}"
  }
}
```

文本响应也可以组合这些变量，例如 `用户 {{path.name}} 的角色是 {{query.role}}，显示名称为 {{json.profile.displayName}}。`。为 `POST /users/{name}` 配置上述 JSON 响应模板，请求需要包含 `role` 查询参数和 JSON 正文。模板变量在独占一个 JSON 字符串时会保留请求值类型，嵌在其他文字中时会转换为文本；请求中缺少变量所指字段时，对应位置会显示 `[missing request field: source.name]` 这类可读标记，其中 `source.name` 会替换为缺失字段的来源和路径。

在“试请求”输入区填写路径、查询参数和 JSON 请求体，点击“试请求预览”即可发送真实请求并查看最终响应。保存模板后，模拟服务也会根据每次实际收到的请求渲染响应，例如：

```sh
curl -i -X POST 'http://127.0.0.1:8000/users/林晓?role=editor' \
  -H 'Content-Type: application/json' \
  -d '{"profile":{"displayName":"晓晓"}}'
curl -i -X POST 'http://127.0.0.1:8000/users/小林?role=viewer' \
  -H 'Content-Type: application/json' \
  -d '{"profile":{"displayName":"小林"}}'
```

两个请求会分别在响应中返回各自的路径名、角色和 `profile.displayName`。路径变量名来自路由路径中的 `{参数名}`；查询变量名与 URL 查询参数一致；JSON 变量名对应请求正文中的字段路径。该功能可与普通响应正文及现有响应场景、请求响应规则共同使用。使用 OpenAPI 文件启动时，响应模板保存在该文件旁的 `<文档名>.response-templates.json` 中。

## 按请求内容返回不同订单结果

用同一个 `POST /orders/query` 查询订单：用户 101 有一笔订单，用户 102 没有订单，用户 103 遇到业务失败。启动 [订单查询示例](examples/request-matching.yaml) 时，Mockdock 会自动读取同目录的 [示例规则](examples/request-matching.response-variants.request-response-rules.json)。

```sh
python3 -m pip install -e .
python3 -m mockdock --文档 examples/request-matching.yaml --主机 127.0.0.1 --端口 8000
```

### 规则和响应序列的执行顺序

打开 `http://127.0.0.1:8000`，选择 `POST /orders/query`。示例已预置“请求头触发失败”规则：条件来源为“请求头”，名称为 `X-Demo-Error`，操作为“存在”，命中后返回 `业务失败`。选中这条规则可编辑条件和响应；例如将操作改为“等于”并把值设为 `1`，则只有请求头值恰好为 `1` 时才命中。也可点击“新增规则”配置其他条件，并在规则卡片中选择已有响应。条件来源还可选“请求方法”；方法条件只支持“等于”，无需填写名称，比较值填写非空 HTTP 方法，例如 `POST`。确认“默认响应”下拉框选中 `默认响应` 后点击“保存规则”。规则仅用于当前选中的路由；可用“上移”“下移”调整优先顺序。配置保存在 OpenAPI 文件旁的 `<文档名>.response-variants.request-response-rules.json`，重启后仍然有效。示例的检查顺序如下：

配置自己的规则时，可以先向目标接口发送一条代表性请求，再在该路由详情的“实际收到的请求”记录中查看查询参数、请求头和请求体。回到该路由的“请求响应规则”面板，按记录中的字段填写条件，并为规则选择已有响应变体。JSON 条件使用点号字段路径，例如请求体中的 `user.id`。这一步是根据记录内容手动配置条件。

也可以从请求日志直接创建规则。下面的请求不会满足示例中预置的四条规则，因此首次返回默认响应。在服务的“请求日志”中展开该记录并点击“保存为模拟规则”，Mockdock 会从请求数据生成条件，并复制这次的响应作为新响应变体。

```sh
curl -i -X POST 'http://127.0.0.1:8000/orders/query?userId=777' \
  -H 'Content-Type: application/json' \
  -H 'X-Request-Trace: capture-rule-demo' \
  --data-raw '{"user":{"id":777}}'
```

规则创建后再次执行相同命令，响应仍使用捕获的响应正文，并包含 `X-Mockdock-Match-Source: rule` 和自动生成的 `X-Mockdock-Matched-Rule-Id`。在请求响应规则面板修改名称、条件、启用状态或返回响应后，点击“保存规则”；删除规则或调整优先顺序后也要保存。

勾选或取消“启用”可切换规则状态；“删除规则”会从编辑中的列表移除规则。新建、修改、启停、排序或删除后，都要点击“保存规则”使整组规则生效。保存空规则数组后，该路由不再按条件选择响应；请求没有显式指定响应且未启用响应顺序播放时，会使用所选默认响应。

| 顺序 | 规则名称 | 条件 | 返回响应 |
| --- | --- | --- | --- |
| 1 | 请求头触发失败 | 请求头 `X-Demo-Error` 存在 | 业务失败 |
| 2 | 用户103业务失败 | JSON 字段 `user.id` 等于数字 `103` | 业务失败 |
| 3 | 用户101订单 | 查询参数 `userId` 等于 `101`，且 JSON 字段 `user.id` 存在 | 正常订单 |
| 4 | 用户102空订单 | 查询参数 `userId` 等于 `102` | 空订单 |

查询参数、请求头和 JSON 字段都支持“等于”“存在”和“不存在”。查询参数按字符串比较，同名参数有一个值相等即可；请求头名称不区分大小写，值按字符串精确比较。空值的参数或请求头仍算存在。JSON 用点号访问嵌套字段，数字 `103` 不等于字符串 `"103"`；字段值为 `null`、`false`、`0` 或 `""` 也算存在。请求方法条件仅支持“等于”，比较值是非空方法字符串并区分大小写精确比较，填写大写方法名，例如 `POST`；它不需要 `key`。规则仍属于指定路由，因此请求须先匹配该路由的方法和路径，再检查规则条件。

例如，要为 `POST /orders/query` 增加请求方法条件，可使用下面的条件对象；命中该路由的 `POST` 请求满足此条件：

```json
{"source":"method","op":"equals","value":"POST"}
```

管理 API 可读取全部路由的规则，并整体替换指定路由的规则配置。`route_id` 使用“HTTP 方法 路径”的形式；`rules` 数组顺序就是匹配顺序，数组中的每一项都需选择该路由已启用的响应变体。

```sh
curl -s http://127.0.0.1:8000/_mockdock/request-response-rules | python3 -m json.tool
curl -i -X PUT 'http://127.0.0.1:8000/_mockdock/request-response-rules' \
  -H 'Content-Type: application/json' \
  -d '{"route_id":"POST /orders/query","rules":[{"id":"header-error","name":"请求头触发失败","enabled":true,"response_variant_id":"业务失败","conditions":[{"source":"header","key":"X-Demo-Error","op":"exists"}]}],"default_response_id":"默认响应"}'
```

`GET` 返回 `routes` 数组，其中包含路由 ID、规则及响应变体。`PUT` 的 `rules` 是该路由的完整规则列表；如需保留其他规则，应一并放入数组。每条规则包含 `id`、`name`、`enabled`、`response_variant_id` 和 `conditions`。条件的 `source` 为 `method`、`query`、`header` 或 `json`。查询参数、请求头和 JSON 字段支持 `equals`、`exists` 或 `missing`；请求方法只支持 `equals`，格式为 `{"source":"method","op":"equals","value":"POST"}`，不带 `key`，且 `value` 必须是非空字符串。其他 `equals` 条件也需提供 `value`。成功保存后规则写入 OpenAPI 文件旁的规则 sidecar 文件。

下面的 `PUT` 会整体替换该路由的规则：只有 `POST /orders/query?userId=101` 同时满足请求方法和查询参数条件时才返回 `正常订单`；随后用真实请求验证命中：

```sh
curl -i -X PUT 'http://127.0.0.1:8000/_mockdock/request-response-rules' \
  -H 'Content-Type: application/json' \
  -d '{"route_id":"POST /orders/query","rules":[{"id":"post-user-101","name":"POST 用户101订单","enabled":true,"response_variant_id":"正常订单","conditions":[{"source":"method","op":"equals","value":"POST"},{"source":"query","key":"userId","op":"equals","value":"101"}]}],"default_response_id":"默认响应"}'
curl -i -X POST 'http://127.0.0.1:8000/orders/query?userId=101' \
  -H 'Content-Type: application/json' \
  --data-raw '{"user":{"id":101}}'
```

可单独运行请求响应规则的 HTTP 测试，验证请求头条件命中、默认响应回退、试请求请求头隔离及规则重启后仍保留：

```sh
python3 -m unittest discover -s tests -p 'test_request_response_rules.py' -v
```

每次请求只选择一个响应，优先级从高到低为：

1. **显式选择**：网页手选场景，或通过 `X-Mockdock-Variant`、`__mockdock_variant`、`__variant`、`X-Mockdock-Scenario`、`__scenario` 指定响应，只影响本次请求，不推进序列。
2. **响应顺序播放**：配置了响应序列时，网页自动选项为“按顺序播放”。真实请求按序列推进，即使 `userId=102` 命中空订单条件，也优先返回当前步骤的响应。
3. **请求响应规则**：从上到下取第一条已启用且所有条件都满足的规则。无条件的规则会匹配所有请求，适合放在最后。
4. **默认响应**：未命中、全部停用或清空规则时，返回选定的默认响应。从未配置规则的接口保留原有行为。

### 用 curl 和网页试请求核对结果

示例未配置响应序列。以下两种方式都不指定场景或变体，只改变请求内容。在另一个终端执行：

```sh
curl -i 'http://127.0.0.1:8000/orders/query?userId=101' \
  -H 'Content-Type: application/json' -d '{"user":{"id":101}}'
curl -i 'http://127.0.0.1:8000/orders/query?userId=102' \
  -H 'Content-Type: application/json' -d '{}'
curl -i 'http://127.0.0.1:8000/orders/query' \
  -H 'Content-Type: application/json' -d '{"user":{"id":103}}'
```

在网页试请求中，将“响应场景”保留为“按请求规则和默认场景自动选择”，`X-Demo-Error` 留空。依次把 `userId` 设为 `101`、`102`、**清空**，每次把 JSON 正文替换为对应命令的 `-d` 内容，点击“发送请求”或“重新发送请求”。

也可直接通过请求头触发示例规则：

```sh
curl -i -X POST 'http://127.0.0.1:8000/orders/query' \
  -H 'Content-Type: application/json' \
  -H 'X-Demo-Error: 1' -d '{}'
```

命中后会返回“业务失败”场景。运行 `python scripts/smoke_request_header_scenarios.py` 可启动临时本地服务并发送真实 HTTP 请求，分别验证请求头命中、未命中时的默认响应及请求日志；脚本会自动清理临时文件并关闭服务。

实测 curl 与网页的响应正文和规则 ID 一致，三次均为 **HTTP 200**、`X-Mockdock-Match-Source: rule`。业务失败看正文中的 `code`，不能只看 HTTP 状态码。

| 用户 | curl 响应头 `X-Mockdock-Matched-Rule-Id` | 网页命中规则 → 命中场景 | 实际响应正文 |
| --- | --- | --- | --- |
| 101 | `user-orders` | 用户101订单 → 正常订单 | `{"code":0,"message":"查询成功","userId":101,"orders":[{"id":"order-1001","product":"演示订单","amount":99}]}` |
| 102 | `user-empty` | 用户102空订单 → 空订单 | `{"code":0,"message":"暂无订单","userId":102,"orders":[]}` |
| 103 | `json-user-error` | 用户103业务失败 → 业务失败 | `{"code":"ORDER_QUERY_FAILED","message":"订单服务暂时不可用，请稍后重试","orders":[]}` |

再核对两种边界情况：给用户 101 的请求加上 `X-Demo-Error: 1`，以及不带该头查询用户 999：

```sh
curl -i 'http://127.0.0.1:8000/orders/query?userId=101' \
  -H 'Content-Type: application/json' -H 'X-Demo-Error: 1' \
  -d '{"user":{"id":101}}'
curl -i 'http://127.0.0.1:8000/orders/query?userId=999' \
  -H 'Content-Type: application/json' -d '{}'
```

- **两条规则都满足**：curl 和网页均命中排在前面的“请求头触发失败”（`header-error`），返回与用户 103 相同的业务失败正文。把“用户101订单”移到最上方并保存，再发送同一请求就会返回正常订单。
- **没有规则满足**：网页显示“未命中规则，使用默认响应 · 命中场景：默认响应”。curl 和网页均返回 HTTP 200、`{"code":0,"message":"未命中规则，使用默认响应","orders":[]}`，来源为 `default`，没有规则 ID 或名称响应头。

`X-Mockdock-Match-Source` 的 `explicit`、`sequence`、`rule`、`default` 分别对应以上四级优先顺序。命中规则时，`X-Mockdock-Matched-Rule` 还会返回 URL 编码的规则名；网页直接显示中文名称、规则 ID 和命中场景。

**无规则对照**：只复制 OpenAPI 文档到新目录，不复制规则或其他配置文件，另起一个服务：

```sh
demo_dir=$(mktemp -d)
cp examples/request-matching.yaml "$demo_dir/"
python3 -m mockdock --文档 "$demo_dir/request-matching.yaml" --主机 127.0.0.1 --端口 8001
```

把第一条 curl 的端口改为 `8001`，其余内容不变。实测用户 101 仍收到文档原有的默认响应（HTTP 200，正文与用户 999 相同），`X-Mockdock-Match-Source: default`，没有命中规则。

## 按 JSON 字段匹配库存结果

库存检查示例包含 [OpenAPI 文档](examples/body_field_matching/stock-check.yaml)、[请求响应规则](examples/body_field_matching/stock-check.response-variants.request-response-rules.json) 和[可执行的 cURL 脚本](examples/body_field_matching/curl-examples.sh)。从仓库根目录启动服务时，Mockdock 会读取文档旁的规则文件。

```sh
python3 -m mockdock --文档 examples/body_field_matching/stock-check.yaml --主机 127.0.0.1 --端口 8000
```

打开 `http://127.0.0.1:8000`，选择 `POST /api/stock/check`，在“请求响应规则”中可以查看示例预置的两条规则和默认响应。若要在其他路由配置相同逻辑，点击“新增规则”，填写规则名称并启用，再添加条件：将“条件来源”设为“JSON 字段”，条件名称或 JSON 路径填 `sku`，操作设为“等于”，比较值分别填 `IN_STOCK` 或 `SOLD_OUT`。两条规则的“规则返回的响应变体”分别选 `IN_STOCK · HTTP 200` 和 `SOLD_OUT · HTTP 409`，并将“默认响应”设为 `默认响应 · HTTP 400`。使用“上移”“下移”调整规则优先级，最后点击“保存规则”。新建、修改、启停、排序和删除规则后都需要再次保存。

规则使用 `source: "json"` 和顶层字段路径 `sku` 精确匹配字符串。Mockdock 从上到下选择第一条已启用且命中的规则。`IN_STOCK` 返回 HTTP 200，`SOLD_OUT` 返回 HTTP 409，`BACKORDER` 等其他 SKU 使用默认 HTTP 400 响应。启动服务后可运行 `bash examples/body_field_matching/curl-examples.sh`，也可通过 `MOCKDOCK_BASE_URL` 指定服务地址。

一次请求的选择优先级依次为显式响应选择、响应顺序播放、请求响应规则和默认响应。显式选择可在“响应场景”中指定，或由请求头 `X-Mockdock-Variant` 等显式参数指定。启用响应顺序播放时，它会在请求响应规则之前选择当前步骤。未配置顺序播放时，规则列表按从上到下检查，首条满足全部条件的已启用规则生效，全部未命中时使用“默认响应”。响应头 `X-Mockdock-Match-Source` 会标记 `explicit`、`sequence`、`rule` 或 `default`。

保存后，规则及每条规则选中的响应写入 OpenAPI 文档旁的 `stock-check.response-variants.request-response-rules.json`；“默认响应”选择写入 `stock-check.response-variants.json`。本示例首次启动时，`stock-check.yaml` 的 `x-mockdock-scenarios.default` 将默认响应设为 `默认响应`。停止并重新运行上面的启动命令后，规则顺序和启用状态从规则文件恢复，默认响应选择从响应场景状态文件恢复。可再次打开“请求响应规则”确认配置，或直接运行 cURL 脚本验证恢复结果。

请求体中的 `apiKey` 使用合成值 `example-secret`。在管理页“请求日志”展开记录后，请求体和复制的 cURL 都会将 `apiKey` 显示为 `[已脱敏]`，占位值无法还原原始凭据。CLI 访问日志只输出请求行和响应状态。

安装 Playwright 和 Chromium 后，可从仓库根目录运行浏览器冒烟检查。

```sh
python3 scripts/smoke_mockdock_body_field_matching.py --launch
```

脚本会从无规则的临时配置启动服务，先记录默认响应，再由 Chromium 在页面中新增并保存两条 JSON 字段规则，然后用真实 HTTP 请求检查交错请求命中、未命中时的默认响应及重启后的规则恢复。脚本会打印产物目录。设置 `MOCKDOCK_ARTIFACT_DIR` 时，产物写入其 `mockdock-body-field-matching/` 子目录，其中 `rules-saved.png` 和 `restarted.png` 分别记录保存规则与重启后的页面，`saved-rules.json` 记录页面保存的规则，`requests-responses.json` 记录保存前后及重启后的 HTTP 结果，`server.log`、`server-restarted.log`、`browser.json` 和 `summary.json` 记录验证过程和结果。

## 编排多步接口流程

启动 Mockdock 后打开首页，选择“流程演练”。点击“导入 JSON 流程”，选择 [examples/scenario-sequence.json](examples/scenario-sequence.json)，再点击“运行流程”。示例依次读取图书列表、查询列表中的第一本图书，并提交该图书的标题和作者。结果区会按执行顺序显示各步骤实际发送的请求、响应状态码、响应头和响应体。

流程文件使用 JSON 格式，包含流程名称和按执行顺序排列的 `steps` 数组。每个步骤可设置 `id`、名称、HTTP 方法、路径、请求头、查询参数、请求体和响应场景。后续步骤可在这些请求字段中引用前一步的响应值，模板格式为 `{{steps.<步骤 id>.body.<字段路径>}}`。数组索引使用点号数字，例如 `{{steps.book_list.body.0.id}}`。也可引用响应状态码和响应头，例如 `{{steps.create_book.status}}`、`{{steps.create_book.headers.Content-Type}}`。独占整个字段的模板会保留响应值类型，嵌入字符串的模板会转换为文本。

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

导入后可在编辑器中调整请求字段、添加或排序步骤，再保存并运行。保存的流程可在“已保存流程”中再次打开，并会写入 OpenAPI 文档同目录下的 `<文档名>.scenario-sequences.json` 文件。服务重启后会自动加载已保存流程。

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

## 创建临时 Webhook 接收地址

临时 Webhook 用来接收第三方平台发出的真实回调。按“安装与启动”运行 Mockdock 后，在首页打开“临时 Webhook”，点击“创建临时地址”，再将页面显示的 URL 配置到第三方平台。Mockdock 会通过真实 HTTP 服务接收 GET、POST 等请求，并返回 `202`；页面每隔约 1.5 秒刷新，显示收到请求的时间、方法、请求头、查询参数和正文。

也可通过管理 API 创建地址，响应中的 `endpoint.url` 是接收地址：

```sh
curl -sS -X POST http://127.0.0.1:8000/_mockdock/webhook/capture/endpoints \
  -H 'Content-Type: application/json' \
  -d '{"name":"支付平台回调"}'
```

创建后，页面会自动选中该地址并显示用于测试的 `curl` 命令。也可用 `GET /_mockdock/webhook/capture/endpoints` 查看已创建地址，再对返回的接收 URL 发送请求。例如：

```sh
curl -i -X POST 'http://127.0.0.1:8000/__mockdock/webhook/替换为返回的令牌?source=demo&attempt=1' \
  -H 'Content-Type: application/json' \
  -H 'X-Provider: example' \
  -d '{"event":"order.created","order_id":"order-1001"}'
```

回到“临时 Webhook”页即可查看这条请求。选择记录后可点击“复制请求内容”，或点击“生成路由草稿”生成包含方法、路径、查询参数、请求头和请求体的 JSON 草稿，再点击“复制草稿”并粘贴到正式 Mock 路由配置中。管理 API 也支持通过 `GET /_mockdock/webhook/capture/endpoints/{id}/requests` 列出请求、通过 `GET /_mockdock/webhook/capture/endpoints/{id}/requests/{请求编号}` 读取详情，以及通过 `POST /_mockdock/webhook/capture/endpoints/{id}/requests/{请求编号}/draft` 生成路由草稿。

## 使用 Webhook 调试工作台

Webhook 调试工作台用于主动构造事件并检查接收端的真实响应。先按“安装与启动”启动 Mockdock，再在另一个终端运行仓库提供的本地接收示例：

```sh
python3 examples/webhook_receiver.py --主机 127.0.0.1 --端口 9000
```

打开 `http://127.0.0.1:8000/`，进入“Webhook 调试”工作区并将接收地址设为 `http://127.0.0.1:9000/webhook`。填写事件名称、需要发送的请求头和 JSON 载荷后，点击发送。工作台会列出发送记录；选中一条记录可查看实际接收端返回的状态码、响应头和响应正文，也可以重发该事件。常用载荷可保存后再次载入编辑，便于反复验证同类事件。

例如，可将事件名称填写为 `order.created`，请求头填写为 `X-Source: mockdock`，JSON 载荷填写为：

```json
{
  "order_id": "order-1001",
  "status": "created"
}
```

本地示例接收端会在终端打印收到的请求头和 JSON 载荷，并返回 `202` 和 JSON 确认正文。工作台显示的发送内容与接收端输出可用于核对事件数据；选择记录并重发后，可再次查看该次接收响应。

## 检查与测试

项目支持 Python 3.10 及更高版本。使用预装 Chromium 的 Python 3.12 环境，可在仓库根目录按以下顺序运行检查：

```sh
python -m pip install -e .
python -m pip install playwright
npm ci --prefix tests/browser
python -m unittest discover -s tests -v
python scripts/smoke_request_response_templates.py
python scripts/smoke_request_body_scenarios.py
python scripts/smoke_request_header_scenarios.py
python scripts/smoke_request_rule_capture.py
python scripts/smoke_request_history.py
python scripts/smoke_mockdock_request_curl_copy.py
python scripts/smoke_mockdock_request_replay.py
python scripts/smoke_request_replay_edit.py
python scripts/smoke_response_scenarios.py
python scripts/smoke_response_latency.py
python scripts/smoke_latency_injection.py
python scripts/smoke_response_delay_preview.py
python scripts/smoke_ci_mock_response.py
python scripts/smoke_conditional_mock_responses.py
python scripts/smoke_request_variants.py
python scripts/smoke_sequential_responses.py
python scripts/smoke_response_sequence.py
python scripts/smoke_retry_response_sequence.py
python scripts/smoke_openapi_import.py
python scripts/smoke_openapi_export.py
python scripts/smoke_har_import.py
python scripts/smoke_acceptance_cases.py
python -m compileall -q mockdock tests
```

`python -m unittest discover -s tests -v` 是 GitHub Actions 使用的完整单元测试命令。`smoke_request_variants.py` 会启动临时服务并实际发送四次 HTTP 请求：查询参数命中返回 `201`，请求头命中返回 `202`，条件均未命中和不带条件参数／请求头时均回退到 `200` 默认响应。`smoke_latency_injection.py` 会通过管理页面将路由延迟从 `700` 毫秒修改为 `1400` 毫秒，再清除延迟；每一步都用真实 HTTP 请求核对响应内容、状态与耗时，并确认未配置延迟的对照路由不受影响。两项脚本仅输出合成请求的状态码、响应正文及白名单配置／耗时字段，自动启动并关闭服务、清理临时文件，可单独复验：

```sh
python scripts/smoke_request_variants.py
python scripts/smoke_latency_injection.py
```

如需单独检查真实 GET、POST 请求与请求日志中的敏感字段脱敏，可运行 `python -m unittest discover -s tests -p 'test_smoke.py' -v`；请求历史记录与清空操作也可通过 `python scripts/smoke_request_history.py` 复验。

本轮失败来源、异常栈、具体补丁及完整工作流复验输出见 `docs/验收记录/CI全绿修复与接口匹配复核.md`。该记录区分远端失败元数据与本地同提交复现，不将其他分支缺失的接口集合导入导出实现记为本分支已修复。

下面的浏览器端到端检查另需安装 Node.js 版 Playwright 依赖，当前环境已预装 Chromium。在仓库根目录执行：

```sh
cd tests/browser
npm ci
npm run smoke
```
