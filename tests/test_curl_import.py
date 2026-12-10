import unittest

from mockdock.curl_import import parse_curl


class CurlImportTest(unittest.TestCase):
    def test_parses_method_query_headers_and_json_body(self):
        command = """curl 'https://api.example.test/v1/orders?expand=items&tag=new&tag=priority' \\
  -H 'Accept: application/json' \\
  -H 'X-Request-Source: terminal' \\
  -H 'Content-Type: application/json' \\
  --data-raw '{"customer":"测试用户","quantity":2}'"""

        request = parse_curl(command)

        self.assertEqual(request["method"], "POST")
        self.assertEqual(request["path"], "/v1/orders")
        self.assertEqual(
            request["query"],
            {"expand": ["items"], "tag": ["new", "priority"]},
        )
        self.assertEqual(
            request["headers"],
            {
                "Accept": "application/json",
                "X-Request-Source": "terminal",
                "Content-Type": "application/json",
            },
        )
        self.assertEqual(request["body"], {"customer": "测试用户", "quantity": 2})

    def test_parses_data_urlencode_values_and_get_query(self):
        request = parse_curl(
            "curl --data-urlencode 'search=green tea' "
            "--data-urlencode '=loose value' "
            "--data-urlencode 'plain value' "
            "--url 'https://api.example.test/search'"
        )

        self.assertEqual(request["method"], "POST")
        self.assertEqual(request["path"], "/search")
        self.assertEqual(
            request["body_text"],
            "search=green%20tea&loose%20value&plain%20value",
        )

        get_request = parse_curl(
            "curl -G --data-urlencode 'q=hello world' "
            "--url 'https://api.example.test/search'"
        )
        self.assertEqual(get_request["method"], "GET")
        self.assertEqual(get_request["query"], {"q": ["hello world"]})
        self.assertEqual(get_request["body_text"], "")

    def test_data_urlencode_file_references_request_pasted_content(self):
        for value in ("@payload.txt", "content@payload.txt"):
            with self.subTest(value=value):
                with self.assertRaisesRegex(ValueError, "请改为粘贴文件内容"):
                    parse_curl(
                        f"curl --data-urlencode '{value}' "
                        "https://api.example.test/search"
                    )


if __name__ == "__main__":
    unittest.main()
