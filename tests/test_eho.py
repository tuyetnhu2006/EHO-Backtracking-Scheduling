"""EHO only. The checker and fitness functions below are test doubles."""
from copy import deepcopy
from pathlib import Path
from random import Random
from unittest.mock import Mock
import unittest

from algorithms.eho import Candidate, make_repair, run, update_clan
from core.data_manager import read_data

ROOT = Path(__file__).resolve().parents[1]


def fake_cost(data, cells):
    return sum(i for i, job in enumerate(cells) if job >= 0)


class EhoTests(unittest.TestCase):
    def setUp(self):
        self.data = read_data(ROOT / "datasets/medium.json")

    def test_medium_with_callbacks_and_history(self):
        seen = []
        progress = []

        def score(data, cells):
            cost = fake_cost(data, cells)
            seen.append(cost)
            return cost

        result = run(self.data, progress.append, evaluate=score, check_constraints=lambda d, c: True,
                     population=23, clans=4, rounds=4)
        self.assertTrue(result.best.valid)
        self.assertEqual(result.best.shortages, ())
        self.assertEqual(len(result.best.cells), 7 * len(self.data["employees"]))
        self.assertEqual(sum(i >= 0 for i in result.best.cells), 112)
        self.assertLess(result.evaluations, 23 * 5)
        self.assertEqual(len(seen), result.evaluations)
        self.assertEqual(result.history[-1], result.best.fitness)
        self.assertEqual(progress, [25, 50, 75, 100])
        self.assertFalse(result.stopped)

    def test_archive_preserves_best_on_equal_coverage(self):
        self.data["demands"] = [dict(self.data["demands"][0], counts=[1] * 7)]
        costs = []

        def score(data, cells):
            costs.append(fake_cost(data, cells))
            return costs[-1]

        minima = []
        result = run(self.data, report=lambda _: minima.append(min(costs)),
                     evaluate=score, population=11, clans=3, rounds=6)
        self.assertEqual(result.history, (min(costs[:11]), *minima))

    def test_only_separated_members_need_scoring_when_nobody_moves(self):
        self.data["demands"] = [dict(self.data["demands"][0], counts=[1] * 7)]
        score = Mock(side_effect=fake_cost)
        checker = Mock(return_value=True)
        result = run(self.data, population=11, clans=3, rounds=6, alpha=0, beta=0,
                     evaluate=score, check_constraints=checker)
        self.assertEqual(result.evaluations, 11 + 3 * 6)
        self.assertEqual(score.call_count, result.evaluations)
        self.assertEqual(checker.call_count, result.evaluations)

    def test_reuse_matches_full_evaluation_even_with_shortages(self):
        for count in (24, 8):
            self.data["employees"] = self.data["employees"][:count]
            options = dict(rounds=10, population=17, clans=4, seed=17, evaluate=fake_cost)
            full = run(self.data, reuse_fitness=False, **options)
            optimized = run(self.data, **options)
            self.assertEqual(full.evaluations, 17 * 11)
            self.assertEqual(optimized.best, full.best)
            self.assertEqual(optimized.history, full.history)

    def test_operator_moves_leader_and_separates_worst(self):
        group = [Candidate((0, 0), (), True, 1), Candidate((1, 0), (), True, 2),
                 Candidate((1, 1), (), True, 3)]
        moved = list(update_clan(group[::-1], Random(42), alpha=0, beta=1))
        self.assertEqual(moved, [(1, 0), (1, 0)])
        moved = list(update_clan(group, Random(1), alpha=0, beta=0))
        self.assertEqual(moved, [(0, 0), (1, 0)])
        moved = list(update_clan(group, Mock(random=Mock(side_effect=[0.5, 0.9, 0.2])), alpha=1, beta=0))
        self.assertEqual(moved, [(0, 0), (0, 0)])

    def test_repair_drops_invalid_inheritance(self):
        cells = [0] * (7 * len(self.data["employees"]))
        cells[1] = 999
        cells[2], cells[3] = 6, 0  # night, then early morning
        repaired, _ = make_repair(self.data, Random(42))(cells)
        self.assertEqual(cells[1], 999)
        self.assertEqual(repaired[0], -1)  # NV01 is away on day 1
        self.assertNotIn(999, repaired)
        self.assertNotEqual(repaired[2:4], (6, 0))
        for j, job in enumerate(self.data["demands"]):
            for day, count in enumerate(job["counts"]):
                self.assertLessEqual(repaired[day::7].count(j), count)
        for index, j in enumerate(repaired):
            if j != -1:
                self.assertIn(self.data["demands"][j]["role"], self.data["employees"][index // 7]["skills"])

    def test_shortage_cannot_be_marked_valid(self):
        self.data["employees"] = self.data["employees"][:1]
        result = run(self.data, rounds=2, check_constraints=lambda d, c: True)
        self.assertFalse(result.best.valid)
        self.assertTrue(result.best.shortages)

    def test_veto_overrides_cost(self):
        self.data["demands"] = [dict(self.data["demands"][0], counts=[1] * 7)]
        first = run(self.data, rounds=1).best.cells
        result = run(self.data, rounds=1, evaluate=lambda d, c: int(c != first),
                     check_constraints=lambda d, c: c != first)
        self.assertTrue(result.best.valid)
        self.assertEqual(result.best.fitness, 1)
        self.assertNotEqual(result.best.cells, first)
        rejected = run(self.data, rounds=1, check_constraints=lambda d, c: False)
        self.assertFalse(rejected.best.valid)

    def test_stopping_and_standalone_mode(self):
        progress = []
        result = run(self.data, progress.append, lambda: bool(progress), rounds=10, reuse_fitness=False)
        self.assertTrue(result.stopped)
        self.assertEqual(progress, [10])
        self.assertEqual(result.history, (None, None))
        self.assertIsNone(result.best.valid)
        self.assertEqual(result.evaluations, 100)

    def test_reproducible_without_mutation(self):
        original = deepcopy(self.data)
        first = run(self.data, rounds=2, seed=57, evaluate=fake_cost)
        self.assertEqual(first, run(self.data, rounds=2, seed=57, evaluate=fake_cost))
        self.assertEqual(self.data, original)

    def test_reject_invalid_settings_and_callbacks(self):
        for options in (dict(rounds=0), dict(population=9), dict(clans=0), dict(alpha=-1),
                        dict(beta=1.1), dict(evaluate=lambda d, c: float("nan")),
                        dict(check_constraints=lambda d, c: "yes")):
            with self.subTest(options=options), self.assertRaises(ValueError):
                run(self.data, **options)


if __name__ == "__main__":
    unittest.main()
