# 请求复制为可重放 curl 命令：门槛与验收核验

- 核验日期：2026-12-15（UTC）
- 核验结论：阻塞；本记录不是调度端 P0 或 WorkBuddy 验收通过凭证。
- 当前分支：`ai/auto-20261215-mockdock-request-curl-copy`
- 当前实现提交：`68beb1cde5c87485e22fe929ae5760cb9294bbe9`

## 调度端与 WorkBuddy 验收

| 核验项 | 状态 | 可核验记录 |
| --- | --- | --- |
| 调度端 P0 准入及验收 | 未提供，未核验 | 仓库和本次可用环境中没有调度记录编号、原始记录链接、逐项结果、验收人或完成时间。 |
| WorkBuddy 全部验收 | 未提供，未核验 | 没有 WorkBuddy 验收运行编号、完整验收清单、逐项结果、附件或完成时间；本地测试不能代替 WorkBuddy 验收。 |
| 门槛满足后开工 | 无法确认 | 缺少可核验的 P0 与 WorkBuddy 完成时间，也没有开工审计时间，无法证明验收门槛先于开工。 |

可见的 Git 提交时间仅能证明提交发生时间：初始功能提交 `b221bea4c97d8906ea25172f2d21892a4f6136e5` 为 `2026-12-15T15:19:01Z`，当前实现提交 `68beb1cde5c87485e22fe929ae5760cb9294bbe9` 为 `2026-12-15T16:20:38Z`。这些时间不是开工时间，也不能替代调度端或 WorkBuddy 记录。因此，本次实现是否在门槛满足后开工仍未证实。

## 本地技术验证

以下结果仅记录本地工程验证，不代表调度验收或 WorkBuddy 验收：

| 验证 | 结果 | 记录 |
| --- | --- | --- |
| `.github/workflows/ci.yml` 全部命令 | 通过 | 在 Python 3.12 虚拟环境执行工作流中的安装、完整单测、全部冒烟命令和编译检查；单测为 60 项通过。 |
| 请求复制为 curl 浏览器冒烟 | 通过 | `python scripts/smoke_request_curl_copy.py` 验证真实剪贴板复制与重放、敏感值脱敏、截图不含哨兵秘密，以及二进制和超限请求体的处理。 |
| 敏感信息扫描 | 通过 | Gitleaks 对当前工作树和 Git 历史扫描均未发现秘密；浏览器冒烟还断言秘密哨兵不会出现在请求日志、页面、截图、复制命令或重放记录中。 |
| `git diff --check` | 通过 | 对本记录暂存后执行 `git diff --cached --check`，无空白错误。 |

工作流运行命令为：

```sh
python -m pip install -e .
python -m unittest discover -s tests -v
python scripts/smoke_request_history.py
python scripts/smoke_response_scenarios.py
python scripts/smoke_response_latency.py
python scripts/smoke_ci_mock_response.py
python scripts/smoke_openapi_import.py
python scripts/smoke_openapi_export.py
python scripts/smoke_acceptance_cases.py
python -m compileall -q mockdock tests
```

## 合并约束与补齐要求

- 当前未合并到 `main`；在外部验收凭证补齐并核验前不得合并。
- 请提供可访问的调度端 P0 原始记录（记录编号或链接、准入结论、逐项验收结果、验收人及完成时间）。
- 请提供 WorkBuddy 完整验收记录（运行编号或链接、完整清单、每项结果、附件、执行人及完成时间）。缺少正式清单时，不能声称“全部验收通过”。
- 请提供可信的开工时间证据，并与上述验收完成时间比对；在该先后关系可证实之前，不得标记“门槛满足后开工”。
- 收到上述资料后应将原始记录编号/链接与逐项结果补入本记录，再由审核方复核；本次本地 CI、浏览器冒烟和秘密扫描均不能解除该阻塞。
