"""Discrete EHO for a seven-day roster.

Adapted from Swarm Intelligence Algorithms, ch. 12, Algorithm 11 and
Listings 12.1–12.2. Shift IDs are categories, so the center uses a mode.
"""
from dataclasses import dataclass
from datetime import datetime, timedelta
from math import isfinite
from random import Random
from statistics import mode

from core.validate_data import check


@dataclass(frozen=True)
class Candidate:
    cells: tuple[int, ...]  # employee * 7 + day -> demand index, -1 for a day off
    shortages: tuple[tuple[int, int, int], ...]  # zero-based day, demand, missing people
    valid: bool | None  # None when fully staffed but not independently checked
    fitness: float | None

    @property
    def rank(self):
        missing = sum(n for _, _, n in self.shortages)
        return self.valid is False, missing, self.fitness if self.fitness is not None else 0


@dataclass(frozen=True)
class Result:
    best: Candidate
    history: tuple[float | None, ...]  # best candidate at initialization, then after each round
    evaluations: int
    stopped: bool


def available(data, job, day, start):
    """Candidates before assigning this week. Day is zero-based."""
    for index, person in enumerate(data["employees"]):
        if person.get("status", "Đang làm") == "Đã nghỉ":
            continue
        if job["role"] not in person["skills"]:
            continue
        if any(a["day"] == day + 1 and a.get("shift") in (None, job["shift"])
               for a in person["unavailable"]):
            continue
        if person.get("previousEnd") and start < datetime.fromisoformat(person["previousEnd"]) + timedelta(hours=data["minRestHours"]):
            continue
        yield index


def make_repair(data, rng):
    """Precompute feasible moves once, then repair each inherited schedule."""
    jobs, people = data["demands"], data["employees"]
    shifts = {s["name"]: s for s in data["shifts"]}
    hours = [shifts[j["shift"]]["hours"] for j in jobs]
    origin = datetime.fromisoformat(data["startDate"])
    rest = data["minRestHours"]
    size = len(jobs)
    counts = [job["counts"][day] for day in range(7) for job in jobs]
    slots = [i for i, count in enumerate(counts) if count]
    starts = [i // size * 24 + shifts[jobs[i % size]["shift"]]["startHour"] for i in range(size * 7)]
    ends = [s + hours[i % size] for i, s in enumerate(starts)]

    # Each bit represents one day and position. Exclude overlapping shifts and short rests.
    conflicts = {}
    eligible = {}
    for i in slots:
        day, j = divmod(i, size)
        start = origin + timedelta(hours=starts[i])
        conflicts[i] = sum(1 << k for k in slots if k // size == day or
                           (starts[i] < ends[k] + rest and starts[k] < ends[i] + rest))
        eligible[i] = list(available(data, jobs[j], day, start))
    order = sorted(slots, key=lambda i: len(eligible[i]) - counts[i])
    allowed = {i: set(eligible[i]) for i in slots}
    bits = [1 << i for i in range(len(counts))]
    positions = [(p // 7, (p % 7) * size) for p in range(len(people) * 7)]
    fill_order = [(i, *divmod(i, size)) for i in order]

    def repair(inherited):
        if len(inherited) != len(people) * 7:
            raise ValueError("Mỗi nhân viên cần đúng 7 ô lịch.")
        cells = [-1] * len(inherited)
        remaining = counts.copy()
        assigned = [0] * len(people)

        for pos, j in enumerate(inherited):
            if type(j) is not int or not 0 <= j < size:
                continue
            e, offset = positions[pos]
            i = offset + j
            if remaining[i] and e in allowed[i] and not assigned[e] & conflicts[i]:
                cells[pos] = j
                assigned[e] |= bits[i]
                remaining[i] -= 1

        for i, day, j in fill_order:
            if not remaining[i]:
                continue
            pool = eligible[i]
            rng.shuffle(pool)
            for e in pool:
                if not assigned[e] & conflicts[i]:
                    cells[e * 7 + day] = j
                    assigned[e] |= bits[i]
                    remaining[i] -= 1
                    if not remaining[i]:
                        break
        missing = tuple((i // size, i % size, remaining[i]) for i in slots if remaining[i])
        return tuple(cells), missing

    return repair


def update_clan(clan, rng, alpha, beta):
    """Move the leader toward the modal roster and others toward the leader."""
    ranked = sorted(clan, key=lambda c: c.rank)
    leader = ranked[0].cells
    # mode breaks ties by first occurrence in rank order. Separate the worst below.
    # Identical columns need no vote.
    center = tuple(col[0] if col.count(col[0]) == len(col) else mode(col)
                   for col in zip(*(c.cells for c in ranked)))
    for index, parent in enumerate(ranked[:-1]):
        target = leader if index else center
        probability = alpha * rng.random() if index else beta
        if parent.cells == target:
            yield parent.cells
        else:
            yield tuple(b if a != b and rng.random() < probability else a
                        for a, b in zip(parent.cells, target))


def run(data, report=lambda percent: None, stopped=lambda: False, *,
        evaluate=None, check_constraints=None, rounds=200, population=50,
        clans=5, alpha=0.5, beta=0.1, seed=42, reuse_fitness=True):
    """Minimize evaluate(data, cells). Disable reuse_fitness for stateful callbacks."""
    check(data)
    if (any(type(n) is not int for n in (rounds, population, clans))
            or rounds < 1 or clans < 1 or population < 2 * clans):
        raise ValueError("Cần ít nhất một vòng và hai cá thể trong mỗi đàn.")
    if any(type(x) not in (float, int) or not 0 <= x <= 1 for x in (alpha, beta)):
        raise ValueError("Alpha và beta phải nằm trong khoảng 0–1.")
    rng = Random(seed)
    repair = make_repair(data, rng)
    empty = (-1,) * (7 * len(data["employees"]))

    evaluations = 0

    def candidate(inherited, previous=None):
        nonlocal evaluations
        # Practices - Search Algorithms, p. 33: evaluate only invalidated fitness.
        # A partial roster must still try to fill gaps, even if it was inherited intact.
        if previous is not None:
            old = previous.get(inherited)
            if old is not None and not old.shortages:
                return old
        cells, shortages = repair(inherited)
        if previous is not None and cells in previous:
            return previous[cells]
        evaluations += 1
        valid = None
        if check_constraints is not None:
            valid = check_constraints(data, cells)
            if type(valid) is not bool:
                raise ValueError("Hàm kiểm tra phải trả về True hoặc False.")
        fitness = None
        if evaluate is not None:
            fitness = evaluate(data, cells)
            if type(fitness) not in (int, float) or not isfinite(fitness):
                raise ValueError("Điểm đánh giá phải là số hữu hạn.")
        return Candidate(cells, shortages, False if shortages else valid, fitness)

    def best_of(groups):
        return min((c for group in groups for c in group), key=lambda c: c.rank)

    size, extra = divmod(population, clans)
    groups = [[candidate(empty) for _ in range(size + (i < extra))] for i in range(clans)]
    best = best_of(groups)
    history = [best.fitness]
    for step in range(rounds):
        if stopped():
            break
        for index, group in enumerate(groups):
            previous = {c.cells: c for c in group} if reuse_fitness else None
            moved = [candidate(cells, previous) for cells in update_clan(group, rng, alpha, beta)]
            moved.append(candidate(empty))  # separation replaces the worst with a fresh individual
            groups[index] = moved
        best = min(best, best_of(groups), key=lambda c: c.rank)
        history.append(best.fitness)
        report((step + 1) * 100 // rounds)
    return Result(best, tuple(history), evaluations, len(history) <= rounds)
