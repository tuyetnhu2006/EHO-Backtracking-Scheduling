from copy import deepcopy
from datetime import datetime, timedelta
from pathlib import Path
import unittest

from algorithms.backtracking import _is_available
from algorithms.eho import available
from core.data_manager import read_data
from core.evaluation import get_violations
from core.validate_data import check


ROOT = Path(__file__).resolve().parents[1]


class EmployeeDataTests(unittest.TestCase):
    def setUp(self):
        self.data = read_data(ROOT / "datasets" / "medium.json")

    def test_roster_has_unique_phone_numbers_and_three_inactive_employees(self):
        employees = self.data["employees"]
        phone_numbers = [employee["sdt"] for employee in employees]

        self.assertEqual(len(phone_numbers), len(set(phone_numbers)))
        self.assertTrue(all(len(phone) == 10 and phone.isdigit() for phone in phone_numbers))
        self.assertEqual(
            sum(employee["status"] == "Đã nghỉ" for employee in employees),
            3,
        )
        check(self.data)

    def test_legacy_roster_without_phone_and_status_remains_valid(self):
        legacy_data = read_data(ROOT / "datasets" / "small.json")

        check(legacy_data)

    def test_invalid_phone_and_status_are_rejected(self):
        invalid_phone_data = deepcopy(self.data)
        invalid_phone_data["employees"][0]["sdt"] = "123"
        with self.assertRaisesRegex(ValueError, "số điện thoại"):
            check(invalid_phone_data)

        invalid_status_data = deepcopy(self.data)
        invalid_status_data["employees"][0]["status"] = "Nghỉ phép"
        with self.assertRaisesRegex(ValueError, "trạng thái"):
            check(invalid_status_data)

    def test_inactive_employees_are_not_scheduling_candidates(self):
        employee_index = next(
            index for index, employee in enumerate(self.data["employees"])
            if employee["status"] == "Đã nghỉ"
        )
        employee = self.data["employees"][employee_index]
        demand_index = next(
            index for index, demand in enumerate(self.data["demands"])
            if demand["role"] in employee["skills"]
        )
        demand = self.data["demands"][demand_index]
        shift = next(item for item in self.data["shifts"] if item["name"] == demand["shift"])
        start = datetime.fromisoformat(self.data["startDate"]) + timedelta(hours=shift["startHour"])

        self.assertFalse(_is_available(self.data, employee_index, 0, demand_index))
        self.assertNotIn(employee_index, list(available(self.data, demand, 0, start)))

        cells = [-1] * (len(self.data["employees"]) * 7)
        cells[employee_index * 7] = demand_index
        violations = get_violations(self.data, cells)
        self.assertTrue(any("đã nghỉ" in violation for violation in violations))


if __name__ == "__main__":
    unittest.main()
