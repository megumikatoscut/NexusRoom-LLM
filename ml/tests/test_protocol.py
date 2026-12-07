import json
import unittest

import tool_protocol
from tool_protocol import native_tool_call, parse_completion, visible_text


SCHEMA = {
    "type": "function",
    "function": {
        "name": "send_file_to_phone",
        "parameters": {
            "type": "object",
            "properties": {
                "path": {"type": "string"},
                "deviceId": {"type": "string"},
            },
            "required": ["path"],
            "additionalProperties": False,
        },
    },
}


class ProtocolTests(unittest.TestCase):
    def test_qwen_tool_call_becomes_openai_function_call(self):
        text, calls = parse_completion(
            "<think>plan</think><tool_call>\n<function=send_file_to_phone>"
            "\n<parameter=path>\nD:\\Share\\交接.txt\n</parameter>"
            "\n<parameter=deviceId>\nandroid-7\n</parameter>"
            "\n</function>\n</tool_call><|im_end|>",
            [SCHEMA],
        )
        self.assertEqual(text, "")
        self.assertEqual(len(calls), 1)
        self.assertEqual(json.loads(calls[0]["function"]["arguments"]), {
            "path": "D:\\Share\\交接.txt", "deviceId": "android-7",
        })
        self.assertEqual(native_tool_call(calls[0])["function"]["name"], "send_file_to_phone")

    def test_text_finishing_token_and_incremental_control_prefix(self):
        self.assertEqual(visible_text("已收到文件。<|im_", False), "已收到文件。")
        self.assertEqual(visible_text("已收到文件。<|im_end|>", True), "已收到文件。")

    def test_rejects_unknown_tools_and_invalid_arguments(self):
        with self.assertRaisesRegex(ValueError, "unregistered"):
            parse_completion("<tool_call><function=delete_files></function></tool_call>", [SCHEMA])
        with self.assertRaisesRegex(ValueError, "Invalid"):
            parse_completion(
                "<tool_call><function=send_file_to_phone>"
                "<parameter=path>\nx\n</parameter><parameter=extra>\ny\n</parameter>"
                "</function></tool_call>",
                [SCHEMA],
            )

    def test_rejects_truncated_parameter_and_native_non_object_arguments(self):
        with self.assertRaisesRegex(ValueError, "Incomplete"):
            parse_completion("<tool_call><function=send_file_to_phone>", [SCHEMA])
        with self.assertRaisesRegex(ValueError, "object"):
            native_tool_call({"function": {"name": "send_file_to_phone", "arguments": "[]"}})

    def test_forced_tool_retry_instruction_recovers_unregistered_call(self):
        instruction = getattr(tool_protocol, "tool_retry_instruction", None)
        self.assertTrue(callable(instruction), "The protocol needs a bounded forced-tool retry instruction")
        self.assertEqual(instruction(
            "list_room_devices",
            ValueError("Model requested an unregistered send_file_to_phone tool"),
        ), "The previous function name was not registered for this step. Call exactly "
           "list_room_devices using its registered schema. Do not call any other function.")

    def test_registered_tool_call_stays_inside_the_supplied_schema(self):
        create_call = getattr(tool_protocol, "registered_tool_call", None)
        self.assertTrue(callable(create_call), "The gateway needs a validated registered-tool call constructor")
        schema = {"type": "function", "function": {
            "name": "list_room_devices",
            "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
        }}
        call = create_call("list_room_devices", {}, [schema])
        self.assertEqual(call["function"]["name"], "list_room_devices")
        self.assertEqual(native_tool_call(call)["function"]["arguments"], {})
        with self.assertRaisesRegex(ValueError, "unregistered"):
            create_call("send_file_to_phone", {}, [schema])
