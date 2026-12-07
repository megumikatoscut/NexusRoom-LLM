import unittest
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from prepare_resume import prepare_resume
from train import training_overrides


class TrainingTests(unittest.TestCase):
    def test_smoke_uses_a_ten_step_limit(self):
        self.assertEqual(training_overrides(True, None, None, None), ["max_steps=10"])

    def test_explicit_step_limit_overrides_the_trial_default(self):
        self.assertEqual(training_overrides(False, 40, None, None), ["max_steps=40"])

    def test_epoch_run_disables_fixed_step_limit(self):
        self.assertEqual(training_overrides(False, None, 1, None), ["num_train_epochs=1", "max_steps=-1"])

    def test_learning_rate_is_overridable_for_a_follow_up_run(self):
        self.assertEqual(training_overrides(False, None, 1, 0.00008),
                         ["num_train_epochs=1", "max_steps=-1", "learning_rate=8e-05"])

    def test_conflicting_or_invalid_limits_are_rejected(self):
        for values in ((False, 0, None, None), (False, None, 0, None), (False, 10, 1, None),
                       (True, None, 1, None), (False, None, None, 0),
                       (False, None, None, float("nan"))):
            with self.subTest(values=values), self.assertRaises(ValueError):
                training_overrides(*values)

    def test_resume_checkpoint_resets_optimizer_and_scheduler_states(self):
        with TemporaryDirectory() as directory:
            source = Path(directory) / "checkpoint-78"
            destination = Path(directory) / "fresh-schedule"
            source.mkdir()
            (source / "adapter_model.safetensors").write_bytes(b"adapter")
            (source / "optimizer.pt").write_bytes(b"optimizer")
            (source / "scheduler.pt").write_bytes(b"scheduler")
            (source / "rng_state.pth").write_bytes(b"rng")
            (source / "trainer_state.json").write_text(json.dumps({"global_step": 78}), encoding="utf-8")

            result = prepare_resume(source, destination)

            self.assertEqual(result["global_step"], 78)
            self.assertTrue(result["optimizer_reset"])
            self.assertTrue((destination / "adapter_model.safetensors").is_file())
            self.assertTrue((destination / "rng_state.pth").is_file())
            self.assertFalse((destination / "optimizer.pt").exists())
            self.assertFalse((destination / "scheduler.pt").exists())
            with self.assertRaises(FileExistsError):
                prepare_resume(source, destination)

    def test_fresh_resume_epoch_restarts_step_and_best_metric_state(self):
        with TemporaryDirectory() as directory:
            source = Path(directory) / "checkpoint-78"
            destination = Path(directory) / "fresh-epoch"
            source.mkdir()
            (source / "adapter_model.safetensors").write_bytes(b"adapter")
            (source / "trainer_state.json").write_text(json.dumps({
                "global_step": 78, "epoch": 0.38, "best_global_step": 78,
                "best_metric": 0.61, "best_model_checkpoint": "checkpoint-78",
                "log_history": [{"step": 78}],
            }), encoding="utf-8")

            result = prepare_resume(source, destination, fresh_epoch=True)
            state = json.loads((destination / "trainer_state.json").read_text(encoding="utf-8"))

            self.assertEqual(result["global_step"], 0)
            self.assertTrue(result["fresh_epoch"])
            self.assertEqual(state["global_step"], 0)
            self.assertEqual(state["epoch"], 0.0)
            self.assertIsNone(state["best_metric"])
            self.assertIsNone(state["best_model_checkpoint"])
            self.assertEqual(state["log_history"], [])
            self.assertTrue((destination / "adapter_model.safetensors").is_file())
