"""Exercise the web planner with the team's solvers and sample data."""
from time import monotonic, sleep
import unittest
from unittest.mock import patch
from copy import deepcopy

from gui.algorithm_view import (
    BT, EHO, SAMPLES, TEMPLATE, Session, make_draft, ordered_search, page,
    progress, roster, settings, shift_time,
)
from core.data_manager import read_data, parse_data
from core.evaluation import check_constraints, evaluate


class AlgorithmViewTests(unittest.TestCase):
    def setUp(self):
        self.state = Session()
        self.state.replace(read_data(SAMPLES["small.json"]), "small.json")

    def run_and_wait(self, **fields):
        self.state.schedule(fields)
        deadline = monotonic() + 15
        while self.state.running and monotonic() < deadline:
            sleep(0.02)
        self.assertFalse(self.state.running)
        self.assertFalse(self.state.notice, self.state.notice)

    def test_week_change_keeps_template_and_clears_old_results(self):
        state = Session()
        original = deepcopy(state.data)
        before = state.version
        state.results[BT] = {}
        state.change_week("2026-12-21")
        self.assertEqual(state.name, "medium.json")
        self.assertNotEqual(state.version, before)
        self.assertFalse(state.results)
        self.assertEqual(state.data["demands"], original["demands"])
        self.assertIn("21/12/2026 – 27/12/2026", page(state))
        self.assertIn("27/12", page(state, "/preview"))
        state.change_week(original["startDate"])
        self.assertEqual(state.data, original)

    def test_invalid_week_does_not_replace_data(self):
        version = self.state.version
        for value in ("2026-12-22", "2026-02-30", "", None):
            with self.assertRaises(ValueError):
                self.state.change_week(value)
        self.assertEqual(self.state.version, version)
        self.state.clear()
        self.assertNotIn('id="week"', page(self.state))

    def test_run_with_week_across_year_boundary(self):
        self.run_and_wait(algorithm=BT, week="2026-12-28")
        state = self.state
        self.assertIn("2027-01-03", roster(state.data, state.results[BT])[0]["days"])
        state.change_week("2026-12-28")
        self.assertIn(BT, state.results)

    def test_compare_and_clear(self):
        self.run_and_wait(algorithm=EHO, compare="", rounds="2", population="6", clans="2")
        self.assertEqual(list(self.state.results), [BT, EHO])
        self.assertEqual(self.state.results[EHO]["rounds"], 2)
        self.assertEqual(self.state.progress, 100)
        for result in self.state.results.values():
            data = self.state.data
            self.assertEqual(result["valid"], check_constraints(data, result["cells"]))
            self.assertEqual(result["fitness"], evaluate(data, result["cells"]))
            schedule = roster(data, result)
            self.assertEqual(len(schedule), len(data["employees"]))
            self.assertTrue(all(len(person["days"]) == 7 for person in schedule))
        self.state.clear()
        self.assertFalse(self.state.results)
        self.assertNotIn("/result/", page(self.state))

    def test_managed_hours(self):
        state = Session()
        self.assertEqual([shift_time(s) for s in state.data["shifts"]], ["07:00–15:00", "15:00–22:00"])
        self.assertNotIn("Tối", page(state, "/preview"))
        self.assertTrue(all(j["shift"] in state.times for j in state.data["demands"]))
        self.assertTrue(all(p["targetNights"] == 0 for p in state.data["employees"]))

    def test_staff_import_from_original_workbook(self):
        document = TEMPLATE.read_bytes()
        self.state.replace(parse_data(document), "sample.xlsx")
        staff = parse_data(document, section="staff", current=self.state.data,
                           excluded_shifts=("tối", "ca tối"))
        self.state.replace(staff, "merged")
        self.assertNotIn("Tối", page(self.state, "/preview"))

    def test_draft_requires_matching_unpublished_week(self):
        state = self.state
        state.replace(read_data(SAMPLES["ca_quan.json"]), "ca_quan.json")
        self.run_and_wait(algorithm=BT)
        employees = [(p["name"], p["skills"][0]) for p in state.data["employees"]]
        def draft(published=(), staff=employees, capacity=2):
            return make_draft(state.data, state.results[BT], published, staff, state.times, capacity, 5)

        week = draft()
        self.assertEqual(len(week), 7)
        for day in week.values():
            self.assertEqual(set(day), {"Sáng", "Chiều"})
            self.assertEqual([len(group) for group in day.values()], [2, 2])
        with self.assertRaisesRegex(ValueError, "đã công bố"):
            draft([state.data["startDate"]])
        with self.assertRaises(ValueError):
            draft(staff=[])
        with self.assertRaises(ValueError):
            draft(capacity=1)
        state.data["shifts"][0]["startHour"] = 6
        with self.assertRaises(ValueError):
            draft()

    def test_limit_does_not_imply_success(self):
        self.run_and_wait(algorithm=BT, max_states="1")
        result = self.state.results[BT]
        self.assertTrue(result["limit"])
        self.assertFalse(result["valid"])
        self.assertEqual(result["states"], 1)

    def test_validation_only_for_selected_solver(self):
        self.assertEqual(settings({"rounds": ""}, BT)["max_states"], 100000)
        for fields in ({"population": "3", "clans": "2"}, {"alpha": "nan"}, {"rounds": "0"}):
            with self.assertRaises(ValueError):
                self.state.schedule(dict(fields, algorithm=EHO))
            self.assertFalse(self.state.running)

    def test_priority_preserves_employee_mapping(self):
        original = deepcopy(self.state.data)
        schedules = set()
        for key in ("none", "specialists", "versatile", "hours"):
            result = ordered_search(self.state.data, priority=key, max_states=1000)
            cells = result["cells"]
            schedules.add(cells)
            self.assertTrue(check_constraints(original, cells))
            self.assertEqual(evaluate(original, cells), result["fitness"])
            self.assertEqual(original, self.state.data)
        self.assertGreater(len(schedules), 1)
        with self.assertRaises(ValueError):
            settings({"priority": "unknown"}, BT)

    def test_progress_during_search(self):
        state = self.state
        state.running = True
        state.started = monotonic() - 3
        state.current = BT
        state.report_states(12500)
        self.assertIn("12,5%", progress(state))
        self.assertIn("12,500 / 100,000", progress(state))
        state.current = EHO
        state.completed = 0
        state.report(2)
        html = progress(state)
        self.assertIn("1 / 50", html)
        self.assertIn("Đang chạy EHO", html)
        self.assertIn("Thời gian đã chạy", html)
        self.assertIn("2%", html)

    def test_sync_staff_keeps_demand_and_rejects_other_week(self):
        data = deepcopy(self.state.data)
        data["employees"][0]["name"] = "Đã cập nhật"
        with patch("gui.algorithm_view.parse_data", return_value=data):
            self.state.sync_staff()
            self.assertEqual(self.state.data["employees"][0]["name"], "Đã cập nhật")
            self.assertEqual(self.state.data["demands"], data["demands"])
            data["startDate"] = "2027-01-04"
            with self.assertRaises(ValueError):
                self.state.sync_staff()
