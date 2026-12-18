"""Run repeatable Backtracking/EHO benchmarks on the bundled roster datasets."""

import argparse
import csv
from math import isfinite
from pathlib import Path
from statistics import mean, stdev
import sys
from time import perf_counter
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from algorithms import backtracking, eho
from core.data_manager import read_data
from core.evaluation import check_constraints, evaluate


DATASET_NAMES = ("small", "medium", "large", "difficult")
DEFAULT_RESULTS_PATH = ROOT / "experiments" / "results.csv"
CSV_FIELDS = (
    "dataset",
    "algorithm",
    "trials",
    "mean_runtime_seconds",
    "min_runtime_seconds",
    "max_runtime_seconds",
    "std_runtime_seconds",
    "runtime_samples_seconds",
    "best_fitness",
    "mean_fitness",
    "valid_schedule_rate",
    "mean_fitness_evaluations",
    "mean_search_states",
    "max_states",
    "eho_rounds",
    "eho_population",
    "eho_clans",
    "seed",
)


def load_datasets(dataset_dir=ROOT / "datasets"):
    """Load the four datasets, logging missing or invalid files."""
    datasets = {}
    for name in DATASET_NAMES:
        path = Path(dataset_dir) / f"{name}.json"
        if not path.is_file():
            print(f"[ERROR] Không tìm thấy dataset: {path}", flush=True)
            continue
        try:
            datasets[name] = read_data(path)
            print(f"[OK] Đã tải dataset: {name}", flush=True)
        except Exception as error:
            print(f"[ERROR] Không đọc được {name}: {error}", flush=True)
    print(f"Đã tải {len(datasets)}/{len(DATASET_NAMES)} dataset.", flush=True)
    return datasets


def _fitness_number(value, algorithm):
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not isfinite(value)
    ):
        raise RuntimeError(f"{algorithm} không trả về Fitness hữu hạn.")
    return float(value)


def _run_backtracking(data, max_states):
    fitness_evaluations = 0
    original_evaluate = backtracking.evaluate

    def counted_evaluate(current_data, cells):
        nonlocal fitness_evaluations
        fitness_evaluations += 1
        return original_evaluate(current_data, cells)

    start = perf_counter()
    with patch.object(backtracking, "evaluate", counted_evaluate):
        result = backtracking.run(data, max_states=max_states)
    runtime = perf_counter() - start

    valid = check_constraints(data, result["cells"])
    if valid != result["is_valid"]:
        raise RuntimeError("Kết quả Backtracking không khớp với bộ kiểm tra lịch.")
    return {
        "runtime": runtime,
        "fitness": _fitness_number(result["fitness"], "Backtracking"),
        "valid": valid,
        "fitness_evaluations": fitness_evaluations,
        "search_states": result["statistics"]["states"],
    }


def _run_eho(data, *, rounds, population, clans, seed):
    fitness_evaluations = 0
    original_evaluate = evaluate

    def counted_evaluate(current_data, cells):
        nonlocal fitness_evaluations
        fitness_evaluations += 1
        return original_evaluate(current_data, cells)

    start = perf_counter()
    result = eho.run(
        data,
        evaluate=counted_evaluate,
        check_constraints=check_constraints,
        rounds=rounds,
        population=population,
        clans=clans,
        seed=seed,
    )
    runtime = perf_counter() - start

    valid = check_constraints(data, result.best.cells)
    if result.best.valid is not valid:
        raise RuntimeError("Kết quả EHO không khớp với bộ kiểm tra lịch.")
    if fitness_evaluations != result.evaluations:
        raise RuntimeError("Số lần đánh giá Fitness của EHO không nhất quán.")
    return {
        "runtime": runtime,
        "fitness": _fitness_number(result.best.fitness, "EHO"),
        "valid": valid,
        "fitness_evaluations": fitness_evaluations,
        "search_states": None,
    }


def _summarize(dataset, algorithm, trials, parameters=None):
    valid_count = sum(trial["valid"] for trial in trials)
    fitnesses = [trial["fitness"] for trial in trials]
    search_states = [trial["search_states"] for trial in trials]
    runtimes = [trial["runtime"] for trial in trials]
    row = {
        "dataset": dataset,
        "algorithm": algorithm,
        "trials": len(trials),
        "mean_runtime_seconds": f"{mean(runtimes):.9f}",
        "min_runtime_seconds": f"{min(runtimes):.9f}",
        "max_runtime_seconds": f"{max(runtimes):.9f}",
        "std_runtime_seconds": f"{stdev(runtimes):.9f}" if len(runtimes) > 1 else "0.000000000",
        "runtime_samples_seconds": ";".join(f"{runtime:.9f}" for runtime in runtimes),
        "best_fitness": f"{min(fitnesses):.6f}",
        "mean_fitness": f"{mean(fitnesses):.6f}",
        "valid_schedule_rate": f"{valid_count / len(trials):.4f}",
        "mean_fitness_evaluations": f'{mean(t["fitness_evaluations"] for t in trials):.2f}',
        "mean_search_states": (
            f"{mean(search_states):.2f}" if all(s is not None for s in search_states) else ""
        ),
    }
    row.update(parameters or {})
    return row


def run_benchmarks(
    *,
    trials=3,
    seed=42,
    max_states=50000,
    eho_rounds=10,
    eho_population=20,
    eho_clans=5,
    output_path=DEFAULT_RESULTS_PATH,
):
    """Run all dataset/algorithm pairs and write aggregate metrics to CSV."""
    if type(trials) is not int or trials < 1:
        raise ValueError("Số lần chạy phải là số nguyên dương.")
    if type(seed) is not int:
        raise ValueError("Seed phải là số nguyên.")
    datasets = load_datasets()
    rows = []
    for dataset_name in DATASET_NAMES:
        if dataset_name not in datasets:
            print(f"[SKIP] {dataset_name}: dữ liệu không khả dụng", flush=True)
            continue
        data = datasets[dataset_name]
        print(f"\n========== DATASET: {dataset_name.upper()} ==========", flush=True)
        for algorithm_name in ("Backtracking", "EHO"):
            trial_results = []
            for trial_index in range(trials):
                print(f"[RUNNING] {dataset_name} | {algorithm_name} | "
                      f"Trial {trial_index + 1}/{trials}", flush=True)
                try:
                    if algorithm_name == "Backtracking":
                        result = _run_backtracking(data, max_states)
                    else:
                        result = _run_eho(
                            data,
                            rounds=eho_rounds,
                            population=eho_population,
                            clans=eho_clans,
                            seed=seed + trial_index,
                        )
                except Exception as error:
                    print(f"[ERROR] {dataset_name} | {algorithm_name} | "
                          f"Trial {trial_index + 1}: {error}", flush=True)
                    continue
                trial_results.append(result)
                print(f"[SUCCESS] runtime={result['runtime']:.9f}s | "
                      f"fitness={result['fitness']:.4f} | valid={result['valid']}",
                      flush=True)
            if not trial_results:
                print(f"[FAILED] {dataset_name} | {algorithm_name}: "
                      "không có trial thành công", flush=True)
                continue
            if len(trial_results) != trials:
                print(f"[WARNING] {dataset_name} | {algorithm_name}: "
                      f"chỉ có {len(trial_results)}/{trials} trial thành công", flush=True)
            rows.append(_summarize(
                dataset_name, algorithm_name, trial_results,
                {
                    "max_states": max_states,
                    "eho_rounds": eho_rounds,
                    "eho_population": eho_population,
                    "eho_clans": eho_clans,
                    "seed": seed,
                },
            ))

    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", newline="", encoding="utf-8") as csv_file:
        writer = csv.DictWriter(csv_file, fieldnames=CSV_FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trials", type=int, default=3, help="Số lần chạy mỗi cặp dữ liệu/thuật toán.")
    parser.add_argument("--seed", type=int, default=42, help="Seed gốc cho EHO.")
    parser.add_argument(
        "--max-states",
        type=int,
        default=50000,
        help="Giới hạn trạng thái Backtracking mỗi lần chạy.",
    )
    parser.add_argument("--eho-rounds", type=int, default=10)
    parser.add_argument("--eho-population", type=int, default=20)
    parser.add_argument("--eho-clans", type=int, default=5)
    parser.add_argument("--output", type=Path, default=DEFAULT_RESULTS_PATH)
    args = parser.parse_args()

    rows = run_benchmarks(
        trials=args.trials,
        seed=args.seed,
        max_states=args.max_states,
        eho_rounds=args.eho_rounds,
        eho_population=args.eho_population,
        eho_clans=args.eho_clans,
        output_path=args.output,
    )
    print(f"Saved {len(rows)} result rows to {args.output}.")
    for row in rows:
        print(
            f'{row["dataset"]} | {row["algorithm"]} | '
            f'avg runtime {row["mean_runtime_seconds"]} s | '
            f'avg Fitness {row["mean_fitness"]} | '
            f'valid {float(row["valid_schedule_rate"]) * 100:.1f}%'
        )


if __name__ == "__main__":
    main()
