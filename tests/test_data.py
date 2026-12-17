from copy import deepcopy
from pathlib import Path
import unittest

from core.data_manager import read_data
from core.validate_data import check
from experiments.benchmark import DATASET_NAMES, load_datasets


ROOT = Path(__file__).resolve().parents[1]


class BenchmarkDataTests(unittest.TestCase):
    def test_all_benchmark_datasets_validate_and_scale_up(self):
        datasets = load_datasets()
        self.assertEqual(tuple(datasets), DATASET_NAMES)

        sizes = {}
        slot_counts = {}
        for name, data in datasets.items():
            check(data)
            sizes[name] = len(data["employees"])
            slot_counts[name] = sum(
                sum(demand["counts"]) for demand in data["demands"]
            )

        self.assertLess(sizes["small"], sizes["medium"])
        self.assertLess(sizes["medium"], sizes["large"])
        self.assertLess(slot_counts["small"], slot_counts["medium"])
        self.assertLess(slot_counts["medium"], slot_counts["large"])
        self.assertLessEqual(sizes["large"], 200)
        self.assertLessEqual(len(datasets["large"]["demands"]), 40)

    def test_dataset_loader_uses_requested_directory(self):
        data = read_data(ROOT / "datasets" / "small.json")
        datasets = load_datasets(ROOT / "datasets")
        self.assertEqual(datasets["small"], data)

    def test_invalid_schedule_input_is_rejected(self):
        data = read_data(ROOT / "datasets" / "small.json")

        invalid_rest = deepcopy(data)
        invalid_rest["minRestHours"] = -1
        with self.assertRaisesRegex(ValueError, "Thời gian nghỉ"):
            check(invalid_rest)

        duplicate_employee = deepcopy(data)
        duplicate_employee["employees"][1]["id"] = duplicate_employee["employees"][0]["id"]
        with self.assertRaisesRegex(ValueError, "mã bị trùng"):
            check(duplicate_employee)

        invalid_counts = deepcopy(data)
        invalid_counts["demands"][0]["counts"] = [1, 1]
        with self.assertRaisesRegex(ValueError, "đủ 7 ngày"):
            check(invalid_counts)


if __name__ == "__main__":
    unittest.main()
