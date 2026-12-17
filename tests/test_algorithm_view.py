"""Exercise the web planner with the team's solvers and sample data."""
from time import monotonic, sleep
import unittest

from gui.algorithm_view import BT, EHO, SAMPLES, Session, page, roster, settings
from core.data_manager import read_data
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
