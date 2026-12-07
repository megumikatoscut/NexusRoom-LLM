import unittest

import tool_catalog
from tool_catalog import focus_tools, transfer_device_id, transfer_tool_choice


def tool(name):
    return {"type": "function", "function": {"name": name, "parameters": {"type": "object"}}}


class ToolCatalogTests(unittest.TestCase):
    def setUp(self):
        self.tools = [tool(name) for name in (
            "glob", "list_room_devices", "send_file_to_phone", "get_device_info",
            "find_phone_files", "list_phone_files", "send_file_to_pc",
        )] + [tool(f"unrelated_{index}") for index in range(30)]

    def test_pc_to_phone_task_gets_file_search_device_and_transfer_tools(self):
        messages = [{"role": "user", "content": "Use glob to find report.txt, then send the file to my Android phone."}]
        focused = focus_tools(messages, self.tools)
        self.assertEqual([item["function"]["name"] for item in focused],
                         ["glob", "list_room_devices", "send_file_to_phone"])

    def test_room_phone_model_name_selects_the_pc_upload_direction(self):
        messages = [{"role": "user", "content": "找到文件，然后发送到 HBN-AL80。"}]
        focused = focus_tools(messages, self.tools)
        self.assertEqual([item["function"]["name"] for item in focused],
                         ["glob", "list_room_devices", "send_file_to_phone"])

    def test_android_to_pc_task_gets_phone_search_and_upload_tools(self):
        messages = [{"role": "user", "content": "Find the phone file and send it to the Windows PC."}]
        focused = focus_tools(messages, self.tools)
        self.assertEqual([item["function"]["name"] for item in focused],
                         ["find_phone_files", "list_phone_files", "send_file_to_pc"])

    def test_non_transfer_task_keeps_the_full_catalog(self):
        messages = [{"role": "user", "content": "What is my phone battery level?"}]
        self.assertIs(focus_tools(messages, self.tools), self.tools)

    def test_small_transfer_catalog_is_still_focused(self):
        messages = [{"role": "user", "content": "Send this file to my phone."}]
        catalog = [tool("send_file_to_phone"), tool("read_file"), tool("capture_screen")]
        self.assertEqual([item["function"]["name"] for item in focus_tools(messages, catalog)],
                         ["send_file_to_phone"])

    def test_pc_file_search_advances_to_room_device_lookup(self):
        messages = [
            {"role": "user", "content": "Find the file and send it to HBN-AL80."},
            {"role": "assistant", "content": None, "tool_calls": [
                {"id": "call-glob", "type": "function",
                 "function": {"name": "glob", "arguments": {"pattern": "report.txt"}}}
            ]},
            {"role": "tool", "tool_call_id": "call-glob", "name": "glob",
             "content": "report.txt"},
        ]
        self.assertEqual(transfer_tool_choice(messages, self.tools), "list_room_devices")
        self.assertEqual([item["function"]["name"] for item in focus_tools(messages, self.tools)],
                         ["list_room_devices"])

    def test_pc_file_search_queries_room_before_using_explicit_device_id(self):
        device_id = "52543b8b1cda4e5a9591e4d6d553c0f4"
        messages = [
            {"role": "user", "content": "Find the file and send it to HBN-AL80. Set deviceId exactly to " + device_id},
            {"role": "assistant", "content": None, "tool_calls": [
                {"id": "call-glob", "type": "function",
                 "function": {"name": "glob", "arguments": {"pattern": "report.txt"}}}
            ]},
            {"role": "tool", "tool_call_id": "call-glob", "name": "glob",
             "content": "report.txt"},
        ]
        self.assertEqual(transfer_tool_choice(messages, self.tools), "list_room_devices")

    def test_pc_transfer_executes_search_before_a_send_call_in_the_same_response(self):
        limit_calls = getattr(tool_catalog, "limit_transfer_calls", None)
        self.assertTrue(callable(limit_calls), "PC transfers must serialize tool calls across result rounds")
        messages = [{"role": "user", "content": "Find the report.txt file and send it to HBN-AL80."}]
        calls = [
            {"id": "call-search", "type": "function", "function": {"name": "glob", "arguments": "{}"}},
            {"id": "call-send", "type": "function", "function": {"name": "send_file_to_phone", "arguments": "{}"}},
        ]
        limited = limit_calls(messages, self.tools, calls)
        self.assertEqual([call["id"] for call in limited], ["call-search"])

    def test_phone_transfer_executes_search_before_upload_in_the_same_response(self):
        limit_calls = getattr(tool_catalog, "limit_transfer_calls", None)
        self.assertTrue(callable(limit_calls), "Phone transfers must serialize tool calls across result rounds")
        tools = [tool(name) for name in ("find_phone_files", "list_phone_files", "send_file_to_pc")]
        messages = [{"role": "user", "content": "Find the report.pdf file and send it to the Windows PC."}]
        calls = [
            {"id": "call-search", "type": "function", "function": {"name": "find_phone_files", "arguments": "{}"}},
            {"id": "call-send", "type": "function", "function": {"name": "send_file_to_pc", "arguments": "{}"}},
        ]
        limited = limit_calls(messages, tools, calls)
        self.assertEqual([call["id"] for call in limited], ["call-search"])

    def test_explicit_device_id_survives_a_tool_result_user_message(self):
        device_id = "52543b8b1cda4e5a9591e4d6d553c0f4"
        messages = [
            {"role": "user", "content": "Find the report.txt file and send it to HBN-AL80. Set deviceId exactly to " + device_id},
            {"role": "assistant", "content": None, "tool_calls": [
                {"id": "call-glob", "type": "function",
                 "function": {"name": "glob", "arguments": "{}"}}
            ]},
            {"role": "user", "content": "The filename search returned one result."},
            {"role": "tool", "tool_call_id": "call-glob", "name": "glob",
             "content": "report.txt"},
            {"role": "assistant", "content": None, "tool_calls": [
                {"id": "call-devices", "type": "function",
                 "function": {"name": "list_room_devices", "arguments": "{}"}}
            ]},
            {"role": "tool", "tool_call_id": "call-devices", "name": "list_room_devices",
             "content": '{"devices":[{"type":"android","id":"' + device_id + '","deviceId":"' + device_id
                        + '","name":"HBN-AL80","online":true,"filesAllowed":true}]}'},
        ]
        self.assertEqual(transfer_tool_choice(messages, self.tools), "send_file_to_phone")
        self.assertEqual([item["function"]["name"] for item in focus_tools(messages, self.tools)],
                         ["send_file_to_phone"])
        self.assertEqual(transfer_device_id(messages, self.tools), device_id)

    def test_prior_task_receipt_does_not_disable_a_new_file_transfer(self):
        messages = [
            {"role": "user", "content": "Send the report.txt file to HBN-AL80."},
            {"role": "assistant", "content": None, "tool_calls": [
                {"id": "old-send", "type": "function",
                 "function": {"name": "send_file_to_phone", "arguments": "{}"}}
            ]},
            {"role": "tool", "tool_call_id": "old-send", "name": "send_file_to_phone",
             "content": '{"verified":true}'},
            {"role": "user", "content": "Find the report.txt file and send it to HBN-AL80."},
            {"role": "assistant", "content": None, "tool_calls": [
                {"id": "new-glob", "type": "function",
                 "function": {"name": "glob", "arguments": "{}"}}
            ]},
            {"role": "tool", "tool_call_id": "new-glob", "name": "glob",
             "content": "report.txt"},
        ]
        self.assertEqual(transfer_tool_choice(messages, self.tools), "list_room_devices")

    def test_pc_transfer_uses_a_unique_matching_online_phone(self):
        messages = [
            {"role": "user", "content": "Find the file and send it to HBN-AL80."},
            {"role": "assistant", "content": None, "tool_calls": [
                {"id": "call-devices", "type": "function",
                 "function": {"name": "list_room_devices", "arguments": "{}"}}
            ]},
            {"role": "tool", "tool_call_id": "call-devices", "name": "list_room_devices",
             "content": '{"devices":[{"type":"android","id":"phone-1","deviceId":"phone-1","name":"HBN-AL80","model":"HBN-AL80","online":true,"filesAllowed":true}]}'},
        ]
        self.assertEqual(transfer_tool_choice(messages, self.tools), "send_file_to_phone")
        self.assertEqual([item["function"]["name"] for item in focus_tools(messages, self.tools)],
                         ["send_file_to_phone"])

    def test_transfer_uses_exact_device_id_from_the_live_room_list(self):
        device_id = "52543b8b1cda4e5a9591e4d6d553c0f4"
        messages = [
            {"role": "user", "content": "Find the file and send it to HBN-AL80. Set deviceId exactly to " + device_id},
            {"role": "assistant", "content": None, "tool_calls": [
                {"id": "call-devices", "type": "function",
                 "function": {"name": "list_room_devices", "arguments": "{}"}}
            ]},
            {"role": "tool", "tool_call_id": "call-devices", "name": "list_room_devices",
             "content": '{"devices":[{"type":"android","id":"' + device_id + '","deviceId":"' + device_id
                        + '","name":"HBN-AL80","model":"HBN-AL80","online":true,"filesAllowed":true}]}'},
        ]
        self.assertEqual(transfer_device_id(messages, self.tools), device_id)

    def test_transfer_rejects_an_explicit_device_id_missing_from_the_room_list(self):
        messages = [
            {"role": "user", "content": "Find the file and send it to HBN-AL80. Set deviceId exactly to " + "a" * 32},
            {"role": "assistant", "content": None, "tool_calls": [
                {"id": "call-devices", "type": "function",
                 "function": {"name": "list_room_devices", "arguments": "{}"}}
            ]},
            {"role": "tool", "tool_call_id": "call-devices", "name": "list_room_devices",
             "content": '{"devices":[{"type":"android","id":"phone-1","deviceId":"phone-1","name":"HBN-AL80","model":"HBN-AL80","online":true,"filesAllowed":true}]}'},
        ]
        self.assertIsNone(transfer_device_id(messages, self.tools))

    def test_pc_transfer_does_not_choose_between_ambiguous_phones(self):
        messages = [
            {"role": "user", "content": "Find the file and send it to a phone."},
            {"role": "assistant", "content": None, "tool_calls": [
                {"id": "call-devices", "type": "function",
                 "function": {"name": "list_room_devices", "arguments": "{}"}}
            ]},
            {"role": "tool", "tool_call_id": "call-devices", "name": "list_room_devices",
             "content": '{"devices":['
                        '{"type":"android","id":"phone-1","name":"Phone A","online":true,"filesAllowed":true},'
                        '{"type":"android","id":"phone-2","name":"Phone B","online":true,"filesAllowed":true}]}'},
        ]
        self.assertIsNone(transfer_tool_choice(messages, self.tools))

    def test_pc_transfer_does_not_send_to_a_different_named_phone(self):
        messages = [
            {"role": "user", "content": "Find the file and send it to HBN-AL80."},
            {"role": "assistant", "content": None, "tool_calls": [
                {"id": "call-devices", "type": "function",
                 "function": {"name": "list_room_devices", "arguments": "{}"}}
            ]},
            {"role": "tool", "tool_call_id": "call-devices", "name": "list_room_devices",
             "content": '{"devices":[{"type":"android","id":"phone-1","name":"Another phone","model":"Pixel","online":true,"filesAllowed":true}]}'},
        ]
        self.assertIsNone(transfer_tool_choice(messages, self.tools))

    def test_verified_pc_to_phone_receipt_disables_more_tool_calls(self):
        messages = [
            {"role": "user", "content": "Find the file and send it to HBN-AL80."},
            {"role": "assistant", "content": None, "tool_calls": [
                {"id": "call-send", "type": "function",
                 "function": {"name": "send_file_to_phone", "arguments": "{}"}}
            ]},
            {"role": "tool", "tool_call_id": "call-send", "name": "send_file_to_phone",
             "content": '{"verified":true,"sha256":"abc"}'},
        ]
        self.assertEqual(transfer_tool_choice(messages, self.tools), "none")

    def test_android_phone_file_search_advances_only_for_one_exact_match(self):
        tools = [tool(name) for name in (
            "find_phone_files", "list_phone_files", "send_file_to_pc",
        )]
        messages = [
            {"role": "user", "content": "Find phone file report.pdf and send it to the Windows PC."},
            {"role": "assistant", "content": None, "tool_calls": [
                {"id": "call-find", "type": "function", "function": {
                    "name": "find_phone_files", "arguments": {"query": "report.pdf"}}}
            ]},
            {"role": "tool", "tool_call_id": "call-find", "name": "find_phone_files",
             "content": '{"files":[{"fileId":"f:12","name":"report.pdf"}]}'},
        ]
        self.assertEqual(transfer_tool_choice(messages, tools), "send_file_to_pc")

    def test_phone_to_pc_transfer_stops_after_upload_receipt(self):
        tools = [tool(name) for name in (
            "find_phone_files", "list_phone_files", "send_file_to_pc",
        )]
        messages = [
            {"role": "user", "content": "Find phone file report.pdf and send it to the Windows PC."},
            {"role": "assistant", "content": None, "tool_calls": [
                {"id": "call-send", "type": "function",
                 "function": {"name": "send_file_to_pc", "arguments": "{}"}}
            ]},
            {"role": "tool", "tool_call_id": "call-send", "name": "send_file_to_pc",
             "content": '{"uploaded":true,"fileId":"f:12"}'},
        ]
        self.assertEqual(transfer_tool_choice(messages, tools), "none")

    def test_failed_search_does_not_force_a_transfer(self):
        messages = [
            {"role": "user", "content": "Find the file and send it to HBN-AL80."},
            {"role": "assistant", "content": None, "tool_calls": [
                {"id": "call-glob", "type": "function",
                 "function": {"name": "glob", "arguments": "{}"}}
            ]},
            {"role": "tool", "tool_call_id": "call-glob", "name": "glob",
             "content": "No files found."},
        ]
        self.assertIsNone(transfer_tool_choice(messages, self.tools))
