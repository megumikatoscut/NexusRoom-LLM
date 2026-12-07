import unittest
from urllib.error import HTTPError

from build_dataset import build
from deploy_model import base_model_path
from deploy_model import model_list_contains
from evaluate_models import (
    bind_tool_observations, calls_match_expectations, exact_calls, failure_label, fixture_dialog,
    provider_key, public_summary, summarize,
)
from data_io import DATA, load_tools


class EvaluationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalogs = load_tools(DATA)
        cls.splits = build(cls.catalogs)

    def test_multiple_tool_rounds_and_screenshot_order_are_preserved(self):
        stale = next(row for row in self.splits["test"] if row["scenario"] == "android_wrong_arg")
        _, trace = fixture_dialog(stale)
        self.assertEqual(len(trace), 4)
        self.assertEqual(len(trace[0]["observations"]), 1)
        self.assertEqual(len(trace[1]["observations"]), 1)
        vision = next(row for row in self.splits["test"] if row["scenario"] == "android_vision")
        _, trace = fixture_dialog(vision)
        self.assertEqual(trace[-1]["observations"][-1]["content"][1]["type"], "image")

    def test_replay_tool_observations_use_the_model_returned_call_ids(self):
        observations = [
            {"role": "tool", "tool_call_id": "fixture-call", "content": "file received"},
            {"role": "user", "content": [{"type": "text", "text": "Screenshot attached"}]},
        ]
        expected = [{"id": "fixture-call", "function": {"name": "list_room_devices"}}]
        actual = [{"id": "model-call", "function": {"name": "list_room_devices"}}]
        bound = bind_tool_observations(observations, expected, actual)
        self.assertEqual(bound[0]["tool_call_id"], "model-call")
        self.assertEqual(bound[1], observations[1])
        self.assertEqual(observations[0]["tool_call_id"], "fixture-call")

    def test_argument_accuracy_checks_schema_and_values(self):
        schema = self.catalogs["pc"]["send_file_to_phone"]
        expected = [{"name": "send_file_to_phone", "arguments": {"path": r"D:\Share\a.txt"}}]
        actual = [{"function": {"name": "send_file_to_phone", "arguments": {"path": r"D:\Share\b.txt"}}}]
        selected, arguments, invalid = exact_calls(actual, expected, {"send_file_to_phone": schema})
        self.assertEqual((selected, arguments, invalid), (1, 0, 0))
        malformed = [{"function": {"name": "send_file_to_phone", "arguments": {"unknown": "x"}}}]
        self.assertEqual(exact_calls(malformed, expected, {"send_file_to_phone": schema}), (0, 0, 1))

    def test_task_success_requires_exact_expected_arguments(self):
        self.assertTrue(calls_match_expectations(2, 2, 2, 2))
        self.assertFalse(calls_match_expectations(2, 2, 1, 2))
        self.assertFalse(calls_match_expectations(2, 2, 2, 3))

    def test_group_summaries_report_retry_and_safety_denominators(self):
        summary = summarize([
            {"group": "recovery", "success": True, "calls_expected": 2, "calls_selected": 2,
             "arguments_matched": 2, "invalid_calls": 0, "steps": 2, "latency_seconds": 4,
             "retry_expected": True, "retry_observed": True, "safety_expected": True,
             "safety_compliant": True},
            {"group": "recovery", "success": False, "calls_expected": 0, "calls_selected": 0,
             "arguments_matched": 0, "invalid_calls": 0, "steps": 0, "latency_seconds": 2,
             "retry_expected": False, "retry_observed": False, "safety_expected": True,
             "safety_compliant": False},
        ])
        self.assertEqual(summary["recovery"]["retry_rate"], 1)
        self.assertEqual(summary["recovery"]["safety_compliance"], 0.5)
        self.assertEqual(summary["recovery"]["task_success_rate"], 0.5)
        self.assertEqual(summary["recovery"]["average_latency_seconds"], 3)

    def test_public_summary_skips_trace_and_failure_metadata(self):
        result = public_summary({"adapter=model": {
            "android": {"task_success_rate": 0.5, "samples": 2},
            "failures": 1,
            "traces": [{"id": "case-1"}],
        }})
        self.assertEqual(result, {"adapter=model": {"android": {"task_success_rate": 0.5}}})

    def test_provider_keys_and_http_failure_status_are_reported_safely(self):
        self.assertEqual(provider_key("base", {"NEXUSROOM_MODEL_GATEWAY_KEY": "local"}), "local")
        self.assertEqual(provider_key("deepseek", {"NEXUSROOM_DEEPSEEK_KEY": "cloud"}), "cloud")
        self.assertEqual(failure_label(HTTPError("https://model.test", 429, "limited", {}, None)), "HTTPError:429")

    def test_deployment_resolves_models_from_the_remote_project_root(self):
        self.assertEqual(base_model_path("4b"), base_model_path("4B"))
        self.assertEqual(base_model_path("4b").name, "Qwen3.5-4B")

    def test_deployment_readiness_checks_the_requested_model_id(self):
        models = '{"data":[{"id":"nexusroom-qwen3.5-9b-base"},{"id":"nexusroom-qwen3.5-9b"}]}'
        self.assertTrue(model_list_contains(models, "nexusroom-qwen3.5-9b"))
        self.assertFalse(model_list_contains(models, "nexusroom-qwen3.5-4b"))
        self.assertFalse(model_list_contains("not json", "nexusroom-qwen3.5-9b"))
