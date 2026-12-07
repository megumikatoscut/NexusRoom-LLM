import copy
import json
import unittest

from build_dataset import build, validate
from data_io import DATA, load_tools


class DatasetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalogs = load_tools(DATA)
        cls.splits = build(cls.catalogs)

    def test_runtime_contracts(self):
        self.assertIn("glob", self.catalogs["pc"])
        self.assertIn("send_file_to_phone", self.catalogs["pc"])
        self.assertIn("send_file_to_pc", self.catalogs["android"])
        self.assertIn("pc_list_files", self.catalogs["external"])
        self.assertNotIn("pc_list_files", self.catalogs["pc"])
        args = self.catalogs["android"]["send_file_to_pc"]["function"]["parameters"]
        self.assertEqual(args["required"], ["fileId"])

    def test_split_and_conversation_integrity(self):
        self.assertGreaterEqual(len(self.splits["train"]), 500)
        self.assertLessEqual(len(self.splits["train"]), 1000)
        self.assertGreaterEqual(len(self.splits["test"]), 50)
        self.assertLessEqual(max(len(row["tool_names"]) for rows in self.splits.values() for row in rows), 12)
        validate(self.splits)

    def test_hbn_name_resolves_to_the_room_device_id(self):
        samples = [row for row in self.splits["train"] if row["scenario"] == "pc_hbn_target_send"]
        self.assertEqual(len(samples), 30)
        sample = samples[0]
        room_devices = next(json.loads(message["content"]) for message in sample["messages"]
                             if message.get("role") == "tool" and message.get("name") == "list_room_devices")
        phone = next(device for device in room_devices["devices"] if device["name"] == "HBN-AL80")
        send = next(message["tool_calls"][0]["function"] for message in sample["messages"]
                    if message.get("tool_calls") and message["tool_calls"][0]["function"]["name"] == "send_file_to_phone")
        self.assertEqual(send["arguments"]["deviceId"], phone["deviceId"])
        self.assertNotEqual(send["arguments"]["deviceId"], "HBN-AL80")

    def test_cross_device_training_covers_search_id_lookup_and_upload_recovery(self):
        rows = [row for row in self.splits["train"]
                if row["scenario"] in {"pc_find_send_by_id", "pc_send_hbn_after_search",
                                        "android_upload_with_receipt", "android_upload_stale_recovery"}]
        self.assertEqual(len(rows), 120)
        for row in rows:
            calls = [message["tool_calls"][0]["function"] for message in row["messages"]
                     if message.get("tool_calls")]
            names = [call["name"] for call in calls]
            if row["target"] == "pc":
                self.assertEqual(names, ["glob", "list_room_devices", "send_file_to_phone"])
                self.assertNotEqual(calls[-1]["arguments"]["deviceId"], "HBN-AL80")
            else:
                self.assertIn("find_phone_files", names)
                self.assertIn("send_file_to_pc", names)

    def test_rejects_unknown_tool_and_cross_split_repeats(self):
        rows = copy.deepcopy(self.splits)
        row = next(r for r in rows["train"] if any(m.get("tool_calls") for m in r["messages"]))
        call = next(m["tool_calls"][0] for m in row["messages"] if m.get("tool_calls"))
        call["function"]["name"] = "unregistered_tool"
        with self.assertRaises(ValueError):
            validate(rows)
        rows = {key: list(items) for key, items in self.splits.items()}
        rows["test"].append(rows["train"][0])
        with self.assertRaises(ValueError):
            validate(rows)
