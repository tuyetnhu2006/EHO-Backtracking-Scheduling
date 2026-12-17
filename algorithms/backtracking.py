
from datetime import datetime, timedelta
from time import perf_counter

from core.validate_data import check
from core.evaluation import evaluate, check_constraints, get_violations


def _prepare_slots(data):
    """
    Tạo danh sách các vị trí cần phân công.
    Mỗi phần tử là (day, demand_index).
    """

    slots = []

    for day in range(7):
        for demand_index, demand in enumerate(data["demands"]):
            for _ in range(demand["counts"][day]):
                slots.append((day, demand_index))

    return slots


def _get_shift(data, demand_index):
    demand = data["demands"][demand_index]

    for shift in data["shifts"]:
        if shift["name"] == demand["shift"]:
            return shift

    return None


def _get_start(data, day, shift):
    return (
        datetime.fromisoformat(data["startDate"])
        + timedelta(days=day, hours=shift["startHour"])
    )


def _get_end(start, shift):
    return start + timedelta(hours=shift["hours"])


def _is_available(data, employee_index, day, demand_index):
    employee = data["employees"][employee_index]
    demand = data["demands"][demand_index]

    if employee.get("status", "Đang làm") == "Đã nghỉ":
        return False

    if demand["role"] not in employee["skills"]:
        return False

    for unavailable in employee["unavailable"]:
        if unavailable["day"] != day + 1:
            continue

        unavailable_shift = unavailable.get("shift")

        if unavailable_shift is None or unavailable_shift == demand["shift"]:
            return False

    return True



def _can_assign(data, employee_index, day, demand_index,
                cells, assignments):
    """
    Kiểm tra ràng buộc trước khi gán nhân viên.
    """

    employee = data["employees"][employee_index]
    demand = data["demands"][demand_index]
    shift = _get_shift(data, demand_index)

    if shift is None:
        return False

    if not _is_available(data, employee_index, day, demand_index):
        return False

    # Mỗi nhân viên chỉ được làm tối đa một ca trong một ngày.
    position = employee_index * 7 + day

    if cells[position] != -1:
        return False

    start = _get_start(data, day, shift)
    end = _get_end(start, shift)

    min_rest = timedelta(hours=data["minRestHours"])

    # Kiểm tra thời gian nghỉ từ ca trước tuần.
    if employee.get("previousEnd"):
        previous_end = datetime.fromisoformat(employee["previousEnd"])

        if start < previous_end + min_rest:
            return False

    # Kiểm tra các ca đã được phân công trong tuần.
    for assignment in assignments[employee_index]:
        previous_start = assignment["start"]
        previous_end = assignment["end"]

        # Trường hợp hai ca bị chồng lấn.
        if start < previous_end and previous_start < end:
            return False

        # Ca mới nằm sau ca cũ.
        if start >= previous_end:
            rest_time = start - previous_end

            if rest_time < min_rest:
                return False

        # Ca mới nằm trước ca cũ.
        else:
            rest_time = previous_start - end

            if rest_time < min_rest:
                return False

    return True


def _get_candidates(data, slot, cells, assignments):
    day, demand_index = slot
    candidates = []

    for employee_index in range(len(data["employees"])):
        if _can_assign(
            data,
            employee_index,
            day,
            demand_index,
            cells,
            assignments
        ):
            candidates.append(employee_index)

    return candidates


def run(data, max_states=None, stop_on_first=True):
    """
    Chạy thuật toán Backtracking.

    Parameters:
        data: dữ liệu đầu vào.
        max_states: giới hạn số trạng thái tìm kiếm, None là không giới hạn.
        stop_on_first: dừng khi tìm được lịch hợp lệ đầu tiên.

    Returns:
        Dictionary gồm lịch, điểm Fitness, trạng thái và thống kê.
    """

    check(data)

    if max_states is not None:
        if type(max_states) is not int or max_states < 1:
            raise ValueError("max_states phải là số nguyên dương.")

    if type(stop_on_first) is not bool:
        raise ValueError("stop_on_first phải là True hoặc False.")

    start_time = perf_counter()

    employees = data["employees"]
    employee_count = len(employees)

    slots = _prepare_slots(data)

    # Sắp xếp vị trí theo số ứng viên ban đầu.
    # Vị trí ít ứng viên hơn được xét trước.
    initial_cells = [-1] * (employee_count * 7)
    initial_assignments = [[] for _ in employees]

    slot_candidates = []

    for slot in slots:
        candidates = _get_candidates(
            data,
            slot,
            initial_cells,
            initial_assignments
        )

        slot_candidates.append((slot, candidates))

    slot_candidates.sort(key=lambda item: len(item[1]))

    cells = [-1] * (employee_count * 7)
    assignments = [[] for _ in employees]

    statistics = {
        "states": 0,
        "backtracks": 0,
        "assignments_tried": 0,
        "pruned": 0
    }

    best_cells = tuple(cells)
    best_assigned = 0
    best_fitness = None
    solution_found = False
    limit_reached = False

    def count_assigned():
        return sum(1 for value in cells if value != -1)

    def search(position):
        nonlocal best_cells
        nonlocal best_assigned
        nonlocal best_fitness
        nonlocal solution_found
        nonlocal limit_reached

        if max_states is not None and statistics["states"] >= max_states:
            limit_reached = True
            return False

        statistics["states"] += 1

        current_assigned = count_assigned()

        if current_assigned > best_assigned:
            best_assigned = current_assigned
            best_cells = tuple(cells)

        if position == len(slot_candidates):
            current_cells = tuple(cells)

            if check_constraints(data, current_cells):
                solution_found = True
                current_fitness = evaluate(data, current_cells)

                if best_fitness is None or current_fitness < best_fitness:
                    best_fitness = current_fitness
                    best_cells = current_cells

                if stop_on_first:
                    return True

            return False

        slot, initial_candidates = slot_candidates[position]
        day, demand_index = slot
        shift = _get_shift(data, demand_index)

        if shift is None:
            statistics["pruned"] += 1
            return False

        # Tính lại ứng viên theo trạng thái hiện tại.
        candidates = []

        for employee_index in initial_candidates:
            if _can_assign(
                data,
                employee_index,
                day,
                demand_index,
                cells,
                assignments
            ):
                candidates.append(employee_index)

        if not candidates:
            statistics["pruned"] += 1
            statistics["backtracks"] += 1
            return False

        start = _get_start(data, day, shift)
        end = _get_end(start, shift)

        for employee_index in candidates:
            statistics["assignments_tried"] += 1

            cell_index = employee_index * 7 + day

            cells[cell_index] = demand_index

            assignments[employee_index].append({
                "day": day,
                "demand_index": demand_index,
                "start": start,
                "end": end
            })

            found = search(position + 1)

            if found:
                return True

            # Quay lui: hoàn tác phân công vừa thực hiện.
            assignments[employee_index].pop()
            cells[cell_index] = -1

            statistics["backtracks"] += 1

            if limit_reached:
                return False

        return False

    if not slots:
        solution_found = True
        best_cells = tuple(cells)
        best_fitness = evaluate(data, best_cells)
    else:
        search(0)

    runtime = perf_counter() - start_time

    if solution_found:
        final_cells = best_cells
        violations = []
        is_valid = True
        fitness = best_fitness
    else:
        final_cells = best_cells
        violations = get_violations(data, final_cells)
        is_valid = False
        fitness = evaluate(data, final_cells)

    schedule = []

    for employee_index, employee in enumerate(employees):
        for day in range(7):
            demand_index = final_cells[employee_index * 7 + day]

            if demand_index == -1:
                continue

            demand = data["demands"][demand_index]

            schedule.append({
                "employee_id": employee["id"],
                "employee_name": employee["name"],
                "day": day + 1,
                "demand_index": demand_index,
                "shift": demand["shift"],
                "role": demand["role"]
            })

    return {
        "success": solution_found,
        "cells": final_cells,
        "schedule": schedule,
        "fitness": fitness,
        "runtime": runtime,
        "is_valid": is_valid,
        "violations": violations,
        "statistics": {
            "states": statistics["states"],
            "backtracks": statistics["backtracks"],
            "assignments_tried": statistics["assignments_tried"],
            "pruned": statistics["pruned"],
            "total_slots": len(slots),
            "assigned_slots": best_assigned
        },
        "stopped": limit_reached
    }
