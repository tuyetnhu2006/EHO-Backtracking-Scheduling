
import json
import unittest
from pathlib import Path

from algorithms.backtracking import run
from core.evaluation import check_constraints


DATA_PATH = Path(__file__).resolve().parents[1] / "datasets" / "small.json"


def load_data():
    with open(DATA_PATH, "r", encoding="utf-8") as file:
        return json.load(file)


class TestBacktracking(unittest.TestCase):

    def setUp(self):
        self.data = load_data()

    def test_small_dataset_has_solution(self):
        result = run(self.data)

        self.assertTrue(result["success"])
        self.assertTrue(result["is_valid"])
        self.assertTrue(
            check_constraints(self.data, result["cells"])
        )

    def test_schedule_covers_all_demands(self):
        result = run(self.data)

        self.assertTrue(result["success"])

        for day in range(7):
            for demand_index, demand in enumerate(self.data["demands"]):
                assigned = 0

                for employee_index in range(len(self.data["employees"])):
                    cell_index = employee_index * 7 + day

                    if result["cells"][cell_index] == demand_index:
                        assigned += 1

                self.assertEqual(assigned, demand["counts"][day])

    def test_insufficient_employees(self):
        data = load_data()

        # Tăng nhu cầu vượt quá số nhân viên có thể đáp ứng.
        data["demands"][0]["counts"] = [100] * 7

        result = run(data)

        self.assertFalse(result["success"])
        self.assertFalse(result["is_valid"])

    def test_no_employee_has_required_skill(self):
        data = load_data()

        for employee in data["employees"]:
            employee["skills"] = ["Không có vị trí này"]

        result = run(data)

        self.assertFalse(result["success"])

    def test_all_employees_unavailable(self):
        data = load_data()

        for employee in data["employees"]:
            employee["unavailable"] = [
                {"day": day}
                for day in range(1, 8)
            ]

        result = run(data)

        self.assertFalse(result["success"])

    def test_state_limit(self):
        result = run(self.data, max_states=1)

        self.assertLessEqual(result["statistics"]["states"], 1)

    def test_statistics_exist(self):
        result = run(self.data)

        self.assertIn("states", result["statistics"])
        self.assertIn("backtracks", result["statistics"])
        self.assertIn("assignments_tried", result["statistics"])
        self.assertGreaterEqual(result["runtime"], 0)

    def test_cells_have_correct_length(self):
        result = run(self.data)

        expected_length = len(self.data["employees"]) * 7

        self.assertEqual(len(result["cells"]), expected_length)


if __name__ == "__main__":
    unittest.main()
