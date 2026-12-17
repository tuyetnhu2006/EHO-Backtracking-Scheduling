
from datetime import datetime, timedelta


def _get_assignment(data, cells):
    employees = data["employees"]
    demands = data["demands"]

    if len(cells) != len(employees) * 7:
        raise ValueError("Số ô lịch không hợp lệ.")

    assignments = []

    for employee_index, employee in enumerate(employees):
        for day in range(7):
            demand_index = cells[employee_index * 7 + day]

            if demand_index == -1:
                continue

            if type(demand_index) is not int:
                raise ValueError("Chỉ số nhu cầu phải là số nguyên.")

            if not 0 <= demand_index < len(demands):
                raise ValueError("Chỉ số nhu cầu không hợp lệ.")

            demand = demands[demand_index]
            shift = next(
                (s for s in data["shifts"] if s["name"] == demand["shift"]),
                None
            )

            if shift is None:
                raise ValueError("Không tìm thấy ca làm việc.")

            start = datetime.fromisoformat(data["startDate"]) + timedelta(
                days=day,
                hours=shift["startHour"]
            )
            end = start + timedelta(hours=shift["hours"])

            assignments.append({
                "employee_index": employee_index,
                "day": day,
                "demand_index": demand_index,
                "employee": employee,
                "demand": demand,
                "shift": shift,
                "start": start,
                "end": end
            })

    return assignments


def get_violations(data, cells):
    """
    Trả về danh sách các vi phạm ràng buộc cứng.
    Một nhân viên chỉ được làm tối đa một ca trong một ngày.
    """

    assignments = _get_assignment(data, cells)
    violations = []

    # Kiểm tra kỹ năng và đăng ký nghỉ.
    for item in assignments:
        employee = item["employee"]
        demand = item["demand"]
        day = item["day"]

        if employee.get("status", "Đang làm") == "Đã nghỉ":
            violations.append(
                f"{employee['name']} đã nghỉ nhưng vẫn được phân công."
            )

        if demand["role"] not in employee["skills"]:
            violations.append(
                f"{employee['name']} không có kỹ năng {demand['role']}."
            )

        for unavailable in employee["unavailable"]:
            if unavailable["day"] == day + 1:
                unavailable_shift = unavailable.get("shift")

                if unavailable_shift is None or unavailable_shift == demand["shift"]:
                    violations.append(
                        f"{employee['name']} làm vào thời gian đã đăng ký nghỉ."
                    )
                    break

    # Kiểm tra một nhân viên không làm hai ca trong cùng ngày.
    employee_days = {}

    for item in assignments:
        key = (item["employee_index"], item["day"])

        if key in employee_days:
            violations.append(
                f"{item['employee']['name']} được phân nhiều ca trong cùng ngày."
            )
        else:
            employee_days[key] = item

    # Kiểm tra thời gian nghỉ giữa hai ca.
    min_rest = data["minRestHours"]

    for employee_index, employee in enumerate(data["employees"]):
        employee_assignments = [
            item for item in assignments
            if item["employee_index"] == employee_index
        ]

        employee_assignments.sort(key=lambda item: item["start"])

        previous_end = None

        if employee.get("previousEnd"):
            previous_end = datetime.fromisoformat(employee["previousEnd"])

        for item in employee_assignments:
            if previous_end is not None:
                required_start = previous_end + timedelta(hours=min_rest)

                if item["start"] < required_start:
                    violations.append(
                        f"{employee['name']} không đủ thời gian nghỉ giữa hai ca."
                    )

            if previous_end is None or item["end"] > previous_end:
                previous_end = item["end"]

    # Kiểm tra nhu cầu nhân sự của từng ngày và từng ca.
    assigned_counts = {}

    for item in assignments:
        key = (item["day"], item["demand_index"])
        assigned_counts[key] = assigned_counts.get(key, 0) + 1

    for day in range(7):
        for demand_index, demand in enumerate(data["demands"]):
            required = demand["counts"][day]
            actual = assigned_counts.get((day, demand_index), 0)

            if actual < required:
                violations.append(
                    f"Ngày {day + 1}, ca {demand['shift']}, "
                    f"vị trí {demand['role']}: thiếu {required - actual} nhân viên."
                )

            if actual > required:
                violations.append(
                    f"Ngày {day + 1}, ca {demand['shift']}, "
                    f"vị trí {demand['role']}: thừa {actual - required} nhân viên."
                )

    return violations


def check_constraints(data, cells):
    """
    Trả về True nếu lịch không có vi phạm ràng buộc cứng.
    """
    return len(get_violations(data, cells)) == 0


def evaluate(data, cells):
    """
    Hàm Fitness dùng chung cho EHO và các thuật toán khác.

    Điểm càng thấp càng tốt.

    Hard constraints:
        Mỗi vi phạm: 10000 điểm.

    Soft constraints:
        - Lệch giờ làm mục tiêu.
        - Lệch số ca tối mục tiêu.
        - Không đáp ứng nguyện vọng.

    targetHours và targetNights là mục tiêu,
    không phải giới hạn tối đa.
    """

    assignments = _get_assignment(data, cells)
    violations = get_violations(data, cells)

    penalty = len(violations) * 10000.0

    employee_hours = [0.0] * len(data["employees"])
    employee_nights = [0] * len(data["employees"])

    for item in assignments:
        index = item["employee_index"]
        employee_hours[index] += item["shift"]["hours"]

        if item["shift"]["night"]:
            employee_nights[index] += 1

    # 1. Độ lệch giờ làm mục tiêu.
    for index, employee in enumerate(data["employees"]):
        target_hours = employee["targetHours"]
        actual_hours = employee_hours[index]

        penalty += abs(actual_hours - target_hours) * 2.0

    # 2. Độ lệch số ca tối mục tiêu.
    for index, employee in enumerate(data["employees"]):
        target_nights = employee["targetNights"]
        actual_nights = employee_nights[index]

        penalty += abs(actual_nights - target_nights) * 3.0

    # 3. Đáp ứng nguyện vọng làm việc.
    for index, employee in enumerate(data["employees"]):
        employee_assignments = [
            item for item in assignments
            if item["employee_index"] == index
        ]

        for wish in employee["wishes"]:
            matched = False

            for item in employee_assignments:
                if item["day"] + 1 != wish["day"]:
                    continue

                preferred_shift = wish.get("shift")

                if preferred_shift is None or preferred_shift == item["demand"]["shift"]:
                    matched = True
                    break

            if not matched:
                penalty += 5.0

    return float(penalty)
