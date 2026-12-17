from pathlib import Path
import unittest

from core.constraint_checker import check_roster_schedule, check_schedule
from core.data_manager import read_data
from core.evaluation import check_constraints, evaluate, get_violations


ROOT = Path(__file__).resolve().parents[1]


def sample_roster():
    return {
        "startDate": "2026-12-14",
        "minRestHours": 11,
        "shifts": [
            {"name": "Sáng", "startHour": 7, "hours": 8, "night": False},
        ],
        "demands": [
            {
                "shift": "Sáng",
                "role": "Pha chế",
                "counts": [1, 0, 0, 0, 0, 0, 0],
            },
        ],
        "employees": [
            {
                "id": "NV01",
                "name": "Nhân viên 1",
                "skills": ["Pha chế"],
                "targetHours": 40,
                "targetNights": 2,
                "unavailable": [],
                "wishes": [{"day": 2, "shift": "Sáng"}],
            },
        ],
    }


class ConstraintCheckerTests(unittest.TestCase):
    def test_project_schedule_adapter_reports_and_accepts_coverage(self):
        data = sample_roster()
        unassigned = check_roster_schedule(data, [-1] * 7)
        self.assertIn("UNDERSTAFFED_SHIFT", {item.code for item in unassigned.violations})

        cells = [0, -1, -1, -1, -1, -1, -1]
        report = check_roster_schedule(data, cells)
        self.assertTrue(report.is_valid)
        self.assertTrue(check_constraints(data, cells))
        self.assertEqual(get_violations(data, cells), [])
        self.assertGreater(evaluate(data, cells), 0)

    def test_project_schedule_checks_inactive_unavailable_and_previous_end(self):
        cells = [0, -1, -1, -1, -1, -1, -1]

        inactive = sample_roster()
        inactive["employees"][0]["status"] = "Đã nghỉ"
        report = check_roster_schedule(inactive, cells)
        self.assertIn(
            "INACTIVE_EMPLOYEE_ASSIGNED",
            {item.code for item in report.violations},
        )

        unavailable = sample_roster()
        unavailable["employees"][0]["unavailable"] = [
            {"day": 1, "shift": "Sáng"}
        ]
        report = check_roster_schedule(unavailable, cells)
        self.assertIn("UNAVAILABLE_DAY", {item.code for item in report.violations})

        previous_shift = sample_roster()
        previous_shift["employees"][0]["previousEnd"] = "2026-12-14T06:00:00"
        report = check_roster_schedule(previous_shift, cells)
        self.assertIn(
            "INSUFFICIENT_REST_FROM_PREVIOUS_WEEK",
            {item.code for item in report.violations},
        )

    def test_target_hours_and_unmet_wishes_are_not_hard_constraints(self):
        data = sample_roster()
        report = check_roster_schedule(
            data,
            [0, -1, -1, -1, -1, -1, -1],
        )
        self.assertTrue(report.is_valid)
        self.assertGreater(evaluate(data, [0, -1, -1, -1, -1, -1, -1]), 0)

    def test_generic_checker_finds_nested_overlap_and_short_rest(self):
        employees = [{"id": "E1", "skills": ["Pha chế"]}]
        shifts = [
            {
                "id": "A", "date": "2026-12-14", "start": "08:00",
                "end": "23:00", "role": "Pha chế", "required_staff": 0,
            },
            {
                "id": "B", "date": "2026-12-14", "start": "10:00",
                "end": "11:00", "role": "Pha chế", "required_staff": 0,
            },
            {
                "id": "C", "date": "2026-12-15", "start": "02:00",
                "end": "03:00", "role": "Pha chế", "required_staff": 0,
            },
        ]
        report = check_schedule(
            employees,
            shifts,
            [("E1", "A"), ("E1", "B"), ("E1", "C")],
            min_rest_hours=11,
            enforce_one_shift_per_day=False,
        )
        codes = {item.code for item in report.violations}
        self.assertIn("SHIFT_OVERLAP", codes)
        self.assertIn("INSUFFICIENT_REST", codes)

    def test_generic_checker_handles_assignment_status_availability_and_periods(self):
        employee = {
            "id": "E1",
            "skills": ["Pha chế"],
            "status": "Đã nghỉ",
            "available": ["Tuesday"],
            "unavailable_periods": [
                {"start": "2026-12-14T07:30:00", "end": "2026-12-14T09:00:00"}
            ],
        }
        shift = {
            "id": "S1",
            "date": "2026-12-14",
            "start": "08:00",
            "end": "12:00",
            "role": "Thu ngân",
            "required_staff": 2,
        }
        report = check_schedule([employee], [shift], [("E1", "S1")])
        codes = {item.code for item in report.violations}
        self.assertIn("INACTIVE_EMPLOYEE_ASSIGNED", codes)
        self.assertIn("NOT_AVAILABLE", codes)
        self.assertIn("UNAVAILABLE_PERIOD", codes)
        self.assertIn("SKILL_MISMATCH", codes)
        self.assertIn("UNDERSTAFFED_SHIFT", codes)

    def test_generic_checker_reports_duplicate_unknown_role_day_and_overstaffing(self):
        employees = [
            {"id": "E1", "skills": ["Pha chế"]},
            {"id": "E2", "skills": ["Pha chế"]},
        ]
        shifts = [
            {
                "id": "S1", "date": "2026-12-14", "start": "08:00",
                "end": "12:00", "role": "Pha chế", "required_staff": 1,
            },
            {
                "id": "S2", "date": "2026-12-14", "start": "14:00",
                "end": "18:00", "role": "Pha chế", "required_staff": 0,
            },
        ]
        assignments = [
            ("E1", "S1"),
            ("E1", "S1"),
            ("E1", "S2"),
            ("E2", "S2", "Thu ngân"),
            ("missing-employee", "S1"),
            ("E2", "missing-shift"),
        ]
        report = check_schedule(employees, shifts, assignments)
        codes = {item.code for item in report.violations}
        self.assertIn("DUPLICATE_ASSIGNMENT", codes)
        self.assertIn("UNKNOWN_EMPLOYEE", codes)
        self.assertIn("UNKNOWN_SHIFT", codes)
        self.assertIn("ROLE_MISMATCH", codes)
        self.assertIn("SKILL_MISMATCH", codes)
        self.assertIn("MULTIPLE_SHIFTS_PER_DAY", codes)
        self.assertIn("INSUFFICIENT_REST", codes)
        self.assertIn("OVERSTAFFED_SHIFT", codes)

    def test_generic_checker_counts_weekly_hours_across_week_boundary(self):
        employees = [{"id": "E1", "skills": ["Pha chế"], "max_hours_per_week": 2}]
        shifts = [{
            "id": "S1",
            "date": "2026-12-20",
            "start": "23:00",
            "end": "03:00",
            "role": "Pha chế",
            "required_staff": 1,
        }]
        report = check_schedule(
            employees,
            shifts,
            [("E1", "S1")],
            min_rest_hours=0,
        )
        hour_violations = [
            item for item in report.violations
            if item.code == "MAX_WEEKLY_HOURS"
        ]
        self.assertEqual(len(hour_violations), 1)
        self.assertEqual(hour_violations[0].details["week"], 52)

    def test_project_adapter_handles_real_dataset_and_rejects_bad_cell_indices(self):
        data = read_data(ROOT / "datasets" / "medium.json")
        report = check_roster_schedule(
            data,
            [-1] * (len(data["employees"]) * 7),
        )
        self.assertFalse(report.is_valid)
        self.assertTrue(any(item.code == "UNDERSTAFFED_SHIFT" for item in report.violations))

        with self.assertRaisesRegex(ValueError, "Chỉ số nhu cầu"):
            check_roster_schedule(data, [False] + [-1] * (len(data["employees"]) * 7 - 1))

        with self.assertRaisesRegex(ValueError, "Chỉ số nhu cầu"):
            check_roster_schedule(data, [-1.0] + [-1] * (len(data["employees"]) * 7 - 1))

        with self.assertRaisesRegex(ValueError, "Số ô lịch"):
            check_roster_schedule(data, [])


if __name__ == "__main__":
    unittest.main()
