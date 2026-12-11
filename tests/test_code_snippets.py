import ast
import json
import shlex
import unittest

from mockdock.code_snippets import generate_code_examples


class CodeSnippetGeneratorTest(unittest.TestCase):
    def test_get_examples_escape_special_url_and_header_values(self):
        url = "http://127.0.0.1:8000/users/林?q=雪&note=it's%20fine"
        header_value = "小林's \\ path & more"
        examples = generate_code_examples(
            {
                "method": "GET",
                "url": url,
                "headers": {"X-Note": header_value},
                "body": None,
            }
        )

        curl_args = shlex.split(examples["curl"].replace(" \\\n", " "))
        self.assertEqual(
            curl_args,
            ["curl", "-X", "GET", url, "-H", "X-Note: " + header_value],
        )
        compile(examples["python"], "<generated Python example>", "exec")
        self.assertIn(json.dumps(url, ensure_ascii=False), examples["javascript"])
        self.assertIn(json.dumps(header_value, ensure_ascii=False), examples["javascript"])
        self.assertNotIn("--data-raw", examples["curl"])

    def test_post_examples_include_body_and_selected_scenario(self):
        url = "http://127.0.0.1:8000/users/林?__scenario=empty"
        body = '{"name":"小林","note":"他说 \'ok\'\\line\\n雪 ☃"}'
        examples = generate_code_examples(
            {
                "method": "POST",
                "url": url,
                "headers": {"Content-Type": "application/json", "X-Note": "a'b"},
                "body": body,
            }
        )

        curl_args = shlex.split(examples["curl"].replace(" \\\n", " "))
        self.assertEqual(curl_args[0:4], ["curl", "-X", "POST", url])
        self.assertEqual(curl_args[-2:], ["--data-raw", body])
        self.assertIn("__scenario=empty", curl_args[3])
        self.assertIn(json.dumps(body, ensure_ascii=False), examples["javascript"])

        python_source = examples["python"]
        compile(python_source, "<generated Python example>", "exec")
        tree = ast.parse(python_source)
        body_assignment = next(
            node
            for node in tree.body
            if isinstance(node, ast.Assign)
            and any(isinstance(target, ast.Name) and target.id == "body" for target in node.targets)
        )
        self.assertEqual(ast.literal_eval(body_assignment.value.func.value), body)
        self.assertIn(json.dumps(url, ensure_ascii=False), python_source)


if __name__ == "__main__":
    unittest.main()
