"""
Constraint checker for both generic shifts and the project's seven-day roster.

Expected input
--------------
employees:
    Iterable of Employee objects or dictionaries. Required fields:
      id (or employee_id)
      skills: iterable of role names
      max_hours_per_week: optional maximum weekly working hours
      status: optional "Đang làm" / "Đã nghỉ" state
      previousEnd: optional datetime string from the preceding week
      unavailable: optional dates, weekday names, or project day/shift records
      available: optional iterable of dates ("YYYY-MM-DD") or weekday names.
        If provided, an assignment is allowed only on a listed date/weekday.
      unavailable_periods: optional iterable of (start, end) datetime-like values
        or dictionaries {"start": ..., "end": ...}.

shifts:
    Iterable of Shift objects or dictionaries. Required fields:
      id (or shift_id), date ("YYYY-MM-DD"), start ("HH:MM"),
      end ("HH:MM"), role, required_staff.
    An end time earlier than or equal to the start time is treated as ending
    on the following day.

assignments:
    Iterable of Assignment objects, dictionaries, or tuples:
      {"employee_id": ..., "shift_id": ..., "role": optional}
      or (employee_id, shift_id[, role])

The checker validates hard constraints only. Soft preferences and fitness
scoring belong in the optimization/evaluation layer.

For the repository's native JSON schema, call check_roster_schedule(data, cells).
The generic check_schedule(employees, shifts, assignments) API remains available.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from math import isfinite
from typing import Any, Iterable, Mapping, Optional

if __package__:
    from .validate_data import check as validate_roster_data
else:
    from validate_data import check as validate_roster_data


@dataclass
class Employee:
    id: str
    skills: set[str] = field(default_factory=set)
    max_hours_per_week: Optional[float] = None
    available: Optional[Iterable[Any]] = None
    unavailable: Iterable[Any] = field(default_factory=list)
    unavailable_periods: list[Any] = field(default_factory=list)
    status: str = "Đang làm"
    previous_end: Optional[str] = None


@dataclass
class Shift:
    id: str
    date: str
    start: str
    end: str
    role: str
    required_staff: int
    schedule_day: Optional[int] = None
    schedule_shift: Optional[str] = None


@dataclass
class Assignment:
    employee_id: str
    shift_id: str
    role: Optional[str] = None


@dataclass
class ConstraintViolation:
    code: str
    message: str
    employee_id: Optional[str] = None
    shift_id: Optional[str] = None
    related_shift_id: Optional[str] = None
    details: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "message": self.message,
            "employee_id": self.employee_id,
            "shift_id": self.shift_id,
            "related_shift_id": self.related_shift_id,
            "details": self.details,
        }


@dataclass
class ConstraintReport:
    is_valid: bool
    violations: list[ConstraintViolation]
    coverage: dict[str, dict[str, int]]
    employee_hours: dict[str, float]

    @property
    def violation_count(self) -> int:
        return len(self.violations)

    def to_dict(self) -> dict[str, Any]:
        return {
            "is_valid": self.is_valid,
            "violation_count": self.violation_count,
            "violations": [v.to_dict() for v in self.violations],
            "coverage": self.coverage,
            "employee_hours": self.employee_hours,
        }


def _get(value: Any, *names: str, default: Any = None) -> Any:
    """Read a field from either a dictionary or an object."""
    for name in names:
        if isinstance(value, Mapping) and name in value:
            return value[name]
        if hasattr(value, name):
            return getattr(value, name)
    return default


def _as_date(value: Any) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value))


def _as_datetime(day: Any, clock: Any) -> datetime:
    d = _as_date(day)
    if isinstance(clock, datetime):
        return datetime.combine(d, clock.time())
    if isinstance(clock, time):
        return datetime.combine(d, clock)
    if isinstance(clock, timedelta):
        return datetime.combine(d, time()) + clock
    return datetime.combine(d, time.fromisoformat(str(clock)))


def _normalize_employee(raw: Any) -> dict[str, Any]:
    employee_id = _get(raw, "id", "employee_id")
    if employee_id is None:
        raise ValueError("Mỗi nhân viên phải có trường 'id' hoặc 'employee_id'.")
    skills = _get(raw, "skills", "positions", default=[]) or []
    if isinstance(skills, str):
        skills = [skills]
    unavailable = _get(raw, "unavailable", "unavailable_days", default=[]) or []
    if isinstance(unavailable, (str, Mapping)):
        unavailable = [unavailable]
    available = _get(raw, "available", "available_days")
    if isinstance(available, str):
        available = [available]
    max_hours = _get(raw, "max_hours_per_week", "max_weekly_hours")
    try:
        max_hours_is_finite = isfinite(float(max_hours))
    except (OverflowError, TypeError, ValueError):
        max_hours_is_finite = False
    if max_hours is not None and (
        isinstance(max_hours, bool)
        or not isinstance(max_hours, (int, float))
        or not max_hours_is_finite
        or max_hours < 0
    ):
        raise ValueError(
            f"Giới hạn giờ làm tuần của nhân viên {employee_id} không hợp lệ."
        )
    status = _get(raw, "status", default="Đang làm")
    if status not in ("Đang làm", "Đã nghỉ"):
        raise ValueError(f"Trạng thái nhân viên {employee_id} không hợp lệ.")
    try:
        normalized_skills = {str(skill) for skill in skills}
        unavailable = list(unavailable)
        if available is not None:
            available = list(available)
        unavailable_periods = list(
            _get(raw, "unavailable_periods", default=[]) or []
        )
    except TypeError as error:
        raise ValueError(
            f"Thông tin kỹ năng hoặc ngày nghỉ của nhân viên {employee_id} không hợp lệ."
        ) from error
    return {
        "id": str(employee_id),
        "skills": normalized_skills,
        "max_hours": max_hours,
        "available": available,
        "unavailable": unavailable,
        "unavailable_periods": unavailable_periods,
        "status": status,
        "previous_end": _get(raw, "previousEnd", "previous_end"),
    }


def _normalize_shift(raw: Any) -> dict[str, Any]:
    shift_id = _get(raw, "id", "shift_id")
    if shift_id is None:
        raise ValueError("Mỗi ca làm phải có trường 'id' hoặc 'shift_id'.")
    day = _get(raw, "date", "day")
    start = _get(raw, "start", "start_time")
    end = _get(raw, "end", "end_time")
    role = _get(raw, "role", "position")
    if None in (day, start, end, role):
        raise ValueError(
            f"Ca {shift_id}: cần có date, start, end và role."
        )
    start_dt = _as_datetime(day, start)
    end_dt = _as_datetime(day, end)
    if end_dt <= start_dt:
        end_dt += timedelta(days=1)
    required = _get(raw, "required_staff", "required", "staff_required", default=0)
    if required is None:
        required = 0
    if type(required) is not int or required < 0:
        raise ValueError(f"Ca {shift_id}: required_staff phải là số nguyên không âm.")
    schedule_day = _get(raw, "schedule_day", "day_index")
    if schedule_day is not None and (
        type(schedule_day) is not int or not 0 <= schedule_day < 7
    ):
        raise ValueError(f"Ca {shift_id}: schedule_day phải nằm trong khoảng 0-6.")
    return {
        "id": str(shift_id),
        "date": _as_date(day),
        "start": start_dt,
        "end": end_dt,
        "role": str(role),
        "required": required,
        "schedule_day": schedule_day,
        "schedule_shift": _get(raw, "schedule_shift"),
    }


def _normalize_assignment(raw: Any) -> dict[str, Any]:
    if isinstance(raw, (tuple, list)):
        if not 2 <= len(raw) <= 3:
            raise ValueError("Assignment dạng tuple phải có (employee_id, shift_id).")
        employee_id, shift_id = raw[0], raw[1]
        role = raw[2] if len(raw) > 2 else None
    else:
        employee_id = _get(raw, "employee_id", "employee", "staff_id")
        shift_id = _get(raw, "shift_id", "shift")
        role = _get(raw, "role", "position")
    if employee_id is None or shift_id is None:
        raise ValueError("Mỗi phân công phải có employee_id và shift_id.")
    return {
        "employee_id": str(_get(employee_id, "id", default=employee_id)),
        "shift_id": str(_get(shift_id, "id", default=shift_id)),
        "role": str(role) if role is not None else None,
    }


def _period_bounds(period: Any) -> tuple[datetime, datetime]:
    if isinstance(period, Mapping):
        start = period.get("start")
        end = period.get("end")
    else:
        try:
            if len(period) != 2:
                raise ValueError
            start, end = period[0], period[1]
        except (TypeError, IndexError, ValueError) as error:
            raise ValueError(
                "Khoảng thời gian không thể làm phải có thời điểm bắt đầu và kết thúc."
            ) from error

    def convert(value: Any) -> datetime:
        if isinstance(value, datetime):
            return value
        try:
            return datetime.fromisoformat(str(value))
        except (TypeError, ValueError) as error:
            raise ValueError(
                "Thời gian trong khoảng không thể làm không hợp lệ."
            ) from error

    start_dt, end_dt = convert(start), convert(end)
    if end_dt <= start_dt:
        raise ValueError("Thời điểm kết thúc phải sau thời điểm bắt đầu.")
    return start_dt, end_dt


def _overlap(a_start: datetime, a_end: datetime,
             b_start: datetime, b_end: datetime) -> bool:
    return a_start < b_end and b_start < a_end


def _matches_day(value: Any, shift: dict[str, Any]) -> bool:
    if isinstance(value, Mapping):
        if shift["schedule_day"] is None:
            return False
        day = value.get("day")
        if type(day) is not int or day != shift["schedule_day"] + 1:
            return False
        requested_shift = value.get("shift")
        return requested_shift is None or requested_shift == shift["schedule_shift"]

    token = str(value).strip().casefold()
    if token == shift["date"].isoformat().casefold():
        return True
    if token == shift["date"].strftime("%A").casefold():
        return True
    if shift["schedule_day"] is not None:
        return token == str(shift["schedule_day"] + 1)
    return False


def _hours_by_week(shifts: list[dict[str, Any]]) -> dict[tuple[int, int], float]:
    totals: dict[tuple[int, int], float] = {}
    for shift in shifts:
        cursor = shift["start"]
        while cursor < shift["end"]:
            iso_year, iso_week, _ = cursor.date().isocalendar()
            next_week = cursor.date() + timedelta(days=7 - cursor.weekday())
            week_end = datetime.combine(
                next_week, time.min, tzinfo=cursor.tzinfo
            )
            segment_end = min(shift["end"], week_end)
            key = (iso_year, iso_week)
            totals[key] = totals.get(key, 0.0) + (
                segment_end - cursor
            ).total_seconds() / 3600.0
            cursor = segment_end
    return totals


def check_schedule(
    employees: Iterable[Any],
    shifts: Iterable[Any],
    assignments: Iterable[Any],
    min_rest_hours: float = 10.0,
    *,
    enforce_one_shift_per_day: bool = True,
) -> ConstraintReport:
    """
    Check a proposed schedule against the project's hard constraints.

    Checks:
      1. No overlapping shifts for one employee.
      2. Minimum rest time between shifts and the previous week's final shift.
      3. Maximum weekly working hours.
      4. Required staffing for each shift and role.
      5. Employee availability / unavailable periods.
      6. Employee skill matches the assigned role.
      7. Retired employees cannot be assigned.
      8. At most one shift per employee per day.

    Returns a ConstraintReport. A schedule is valid only when no violation
    is reported. Missing staffing is reported after all assignments are read.
    """
    try:
        min_rest_is_finite = isfinite(float(min_rest_hours))
    except (OverflowError, TypeError, ValueError):
        min_rest_is_finite = False
    if (
        isinstance(min_rest_hours, bool)
        or not isinstance(min_rest_hours, (int, float))
        or not min_rest_is_finite
        or min_rest_hours < 0
    ):
        raise ValueError("min_rest_hours phải là số hữu hạn không âm.")

    employee_map: dict[str, dict[str, Any]] = {}
    for raw in employees:
        employee = _normalize_employee(raw)
        if employee["id"] in employee_map:
            raise ValueError(f"Trùng mã nhân viên: {employee['id']}")
        employee_map[employee["id"]] = employee

    shift_map: dict[str, dict[str, Any]] = {}
    for raw in shifts:
        shift = _normalize_shift(raw)
        if shift["id"] in shift_map:
            raise ValueError(f"Trùng mã ca làm: {shift['id']}")
        shift_map[shift["id"]] = shift

    normalized_assignments = [_normalize_assignment(a) for a in assignments]
    violations: list[ConstraintViolation] = []
    assigned_by_employee: dict[str, list[dict[str, Any]]] = {
        employee_id: [] for employee_id in employee_map
    }
    assigned_counts = {shift_id: 0 for shift_id in shift_map}
    employee_hours = {employee_id: 0.0 for employee_id in employee_map}
    seen_pairs: set[tuple[str, str]] = set()

    for assignment in normalized_assignments:
        employee_id = assignment["employee_id"]
        shift_id = assignment["shift_id"]

        employee_exists = employee_id in employee_map
        shift_exists = shift_id in shift_map
        if not employee_exists:
            violations.append(ConstraintViolation(
                "UNKNOWN_EMPLOYEE",
                f"Không tìm thấy nhân viên '{employee_id}'.",
                employee_id=employee_id,
                shift_id=shift_id,
            ))
        if not shift_exists:
            violations.append(ConstraintViolation(
                "UNKNOWN_SHIFT",
                f"Không tìm thấy ca làm '{shift_id}'.",
                employee_id=employee_id,
                shift_id=shift_id,
            ))
        if not employee_exists or not shift_exists:
            continue

        pair = (employee_id, shift_id)
        if pair in seen_pairs:
            violations.append(ConstraintViolation(
                "DUPLICATE_ASSIGNMENT",
                f"Nhân viên {employee_id} được phân công trùng vào ca {shift_id}.",
                employee_id=employee_id,
                shift_id=shift_id,
            ))
            continue
        seen_pairs.add(pair)

        employee = employee_map[employee_id]
        shift = shift_map[shift_id]
        assigned_role = assignment["role"]
        if assigned_role is None:
            assigned_role = shift["role"]

        if employee["status"] == "Đã nghỉ":
            violations.append(ConstraintViolation(
                "INACTIVE_EMPLOYEE_ASSIGNED",
                f"Nhân viên {employee_id} đã nghỉ nhưng vẫn được phân công.",
                employee_id=employee_id,
                shift_id=shift_id,
            ))

        if assigned_role != shift["role"]:
            violations.append(ConstraintViolation(
                "ROLE_MISMATCH",
                f"Vai trò phân công không khớp với vai trò yêu cầu của ca {shift_id}.",
                employee_id=employee_id,
                shift_id=shift_id,
                details={"assigned_role": assigned_role, "required_role": shift["role"]},
            ))

        if assigned_role not in employee["skills"]:
            violations.append(ConstraintViolation(
                "SKILL_MISMATCH",
                f"Nhân viên {employee_id} không có kỹ năng '{assigned_role}'.",
                employee_id=employee_id,
                shift_id=shift_id,
                details={"employee_skills": sorted(employee["skills"]), "role": assigned_role},
            ))

        if any(_matches_day(day, shift) for day in employee["unavailable"]):
            violations.append(ConstraintViolation(
                "UNAVAILABLE_DAY",
                f"Nhân viên {employee_id} không thể làm việc vào ngày {shift['date'].isoformat()}.",
                employee_id=employee_id,
                shift_id=shift_id,
            ))
        available = employee["available"]
        if available is not None and not any(
            _matches_day(day, shift) for day in available
        ):
            violations.append(ConstraintViolation(
                "NOT_AVAILABLE",
                f"Nhân viên {employee_id} không đăng ký làm việc vào ngày {shift['date'].isoformat()}.",
                employee_id=employee_id,
                shift_id=shift_id,
            ))

        for period in employee["unavailable_periods"]:
            p_start, p_end = _period_bounds(period)
            if _overlap(shift["start"], shift["end"], p_start, p_end):
                violations.append(ConstraintViolation(
                    "UNAVAILABLE_PERIOD",
                    f"Ca {shift_id} nằm trong khoảng thời gian nhân viên {employee_id} không thể làm.",
                    employee_id=employee_id,
                    shift_id=shift_id,
                    details={"unavailable_start": p_start.isoformat(),
                             "unavailable_end": p_end.isoformat()},
                ))
                break

        assigned_by_employee[employee_id].append(shift)
        assigned_counts[shift_id] += 1
        employee_hours[employee_id] += (
            shift["end"] - shift["start"]
        ).total_seconds() / 3600.0

    # Check employee-level time constraints.
    for employee_id, employee_shifts in assigned_by_employee.items():
        ordered = sorted(employee_shifts, key=lambda item: item["start"])

        if enforce_one_shift_per_day:
            shifts_by_day: dict[Any, list[dict[str, Any]]] = {}
            for shift in ordered:
                day = shift["schedule_day"]
                if day is None:
                    day = shift["date"]
                shifts_by_day.setdefault(day, []).append(shift)
            for day, day_shifts in shifts_by_day.items():
                if len(day_shifts) > 1:
                    for extra in day_shifts[1:]:
                        violations.append(ConstraintViolation(
                            "MULTIPLE_SHIFTS_PER_DAY",
                            f"Nhân viên {employee_id} được xếp nhiều hơn một ca trong ngày {day}.",
                            employee_id=employee_id,
                            shift_id=extra["id"],
                            related_shift_id=day_shifts[0]["id"],
                        ))

        for index, previous in enumerate(ordered):
            for current_index, current in enumerate(
                ordered[index + 1:], start=index + 1
            ):
                if _overlap(
                    previous["start"], previous["end"],
                    current["start"], current["end"]
                ):
                    violations.append(ConstraintViolation(
                        "SHIFT_OVERLAP",
                        f"Hai ca {previous['id']} và {current['id']} bị trùng thời gian đối với nhân viên {employee_id}.",
                        employee_id=employee_id,
                        shift_id=current["id"],
                        related_shift_id=previous["id"],
                    ))
                    continue
                latest_prior = max(
                    ordered[:current_index],
                    key=lambda item: item["end"]
                )
                if previous is not latest_prior:
                    continue
                rest_hours = (
                    current["start"] - previous["end"]
                ).total_seconds() / 3600.0
                if rest_hours < min_rest_hours:
                    violations.append(ConstraintViolation(
                        "INSUFFICIENT_REST",
                        f"Thời gian nghỉ của nhân viên {employee_id} giữa ca {previous['id']} và {current['id']} là {rest_hours:.2f} giờ, thấp hơn mức tối thiểu {min_rest_hours:.2f} giờ.",
                        employee_id=employee_id,
                        shift_id=current["id"],
                        related_shift_id=previous["id"],
                        details={"actual_rest_hours": round(rest_hours, 2),
                                 "minimum_rest_hours": min_rest_hours},
                    ))

        previous_end = employee_map[employee_id]["previous_end"]
        if previous_end is not None:
            try:
                previous_end = (
                    previous_end
                    if isinstance(previous_end, datetime)
                    else datetime.fromisoformat(str(previous_end))
                )
            except (TypeError, ValueError) as error:
                raise ValueError(
                    f"Giờ kết thúc ca trước của nhân viên {employee_id} không hợp lệ."
                ) from error
            for shift in ordered:
                rest_hours = (
                    shift["start"] - previous_end
                ).total_seconds() / 3600.0
                if rest_hours < min_rest_hours:
                    violations.append(ConstraintViolation(
                        "INSUFFICIENT_REST_FROM_PREVIOUS_WEEK",
                        f"Nhân viên {employee_id} không đủ thời gian nghỉ từ ca trước tuần.",
                        employee_id=employee_id,
                        shift_id=shift["id"],
                        details={"previous_end": previous_end.isoformat(),
                                 "actual_rest_hours": round(rest_hours, 2),
                                 "minimum_rest_hours": min_rest_hours},
                    ))
                    break

        max_hours = employee_map[employee_id]["max_hours"]
        if max_hours is not None:
            for (iso_year, iso_week), actual in _hours_by_week(
                employee_shifts
            ).items():
                if actual <= float(max_hours):
                    continue
                violations.append(ConstraintViolation(
                    "MAX_WEEKLY_HOURS",
                    f"Nhân viên {employee_id} được xếp {actual:.2f} giờ trong tuần {iso_week}/{iso_year}, vượt giới hạn {float(max_hours):.2f} giờ/tuần.",
                    employee_id=employee_id,
                    details={"year": iso_year, "week": iso_week,
                             "actual_hours": round(actual, 2),
                             "max_hours_per_week": float(max_hours)},
                ))

    # Check coverage after all assignments have been counted.
    coverage: dict[str, dict[str, int]] = {}
    for shift_id, shift in shift_map.items():
        assigned = assigned_counts[shift_id]
        coverage[shift_id] = {
            "required": shift["required"],
            "assigned": assigned,
            "missing": max(0, shift["required"] - assigned),
            "excess": max(0, assigned - shift["required"]),
        }
        if assigned < shift["required"]:
            violations.append(ConstraintViolation(
                "UNDERSTAFFED_SHIFT",
                f"Ca {shift_id} thiếu {shift['required'] - assigned} nhân viên (cần {shift['required']}, hiện có {assigned}).",
                shift_id=shift_id,
                details=coverage[shift_id].copy(),
            ))
        elif assigned > shift["required"]:
            violations.append(ConstraintViolation(
                "OVERSTAFFED_SHIFT",
                f"Ca {shift_id} dư {assigned - shift['required']} nhân viên (cần {shift['required']}, hiện có {assigned}).",
                shift_id=shift_id,
                details=coverage[shift_id].copy(),
            ))

    return ConstraintReport(
        is_valid=(len(violations) == 0),
        violations=violations,
        coverage=coverage,
        employee_hours={key: round(value, 2) for key, value in employee_hours.items()},
    )


def validate_schedule(*args: Any, **kwargs: Any) -> bool:
    """Convenience wrapper: return True if the schedule satisfies hard constraints."""
    return check_schedule(*args, **kwargs).is_valid


def check_roster_schedule(data: Mapping[str, Any], cells: Iterable[int]) -> ConstraintReport:
    """Validate the project's seven-day employee/demand/cells representation."""
    validate_roster_data(data)
    employees = data["employees"]
    demands = data["demands"]
    try:
        cell_values = list(cells)
    except TypeError as error:
        raise ValueError("Số ô lịch không hợp lệ.") from error
    expected_cells = len(employees) * 7
    if len(cell_values) != expected_cells:
        raise ValueError("Số ô lịch không hợp lệ.")

    shift_definitions = {shift["name"]: shift for shift in data["shifts"]}
    first_day = date.fromisoformat(data["startDate"])
    shifts = []
    shift_ids: dict[tuple[int, int], str] = {}
    for day in range(7):
        work_date = first_day + timedelta(days=day)
        for demand_index, demand in enumerate(demands):
            shift_definition = shift_definitions[demand["shift"]]
            start = datetime.combine(work_date, time()) + timedelta(
                hours=shift_definition["startHour"]
            )
            end = start + timedelta(hours=shift_definition["hours"])
            shift_id = f"day{day + 1}:demand{demand_index + 1}"
            shift_ids[(day, demand_index)] = shift_id
            shifts.append({
                "id": shift_id,
                "date": work_date.isoformat(),
                "start": start.time().isoformat(timespec="seconds"),
                "end": end.time().isoformat(timespec="seconds"),
                "role": demand["role"],
                "required_staff": demand["counts"][day],
                "schedule_day": day,
                "schedule_shift": demand["shift"],
            })

    assignments = []
    for employee_index in range(len(employees)):
        for day in range(7):
            demand_index = cell_values[employee_index * 7 + day]
            if type(demand_index) is int and demand_index == -1:
                continue
            if type(demand_index) is not int:
                raise ValueError("Chỉ số nhu cầu phải là số nguyên.")
            if not 0 <= demand_index < len(demands):
                raise ValueError("Chỉ số nhu cầu không hợp lệ.")
            assignments.append({
                "employee_id": employees[employee_index]["id"],
                "shift_id": shift_ids[(day, demand_index)],
            })

    return check_schedule(
        employees,
        shifts,
        assignments,
        min_rest_hours=data["minRestHours"],
        enforce_one_shift_per_day=True,
    )


def get_violations(data: Mapping[str, Any], cells: Iterable[int]) -> list[str]:
    """Return hard-constraint messages for the project's roster representation."""
    return [
        violation.message
        for violation in check_roster_schedule(data, cells).violations
    ]


def check_constraints(data: Mapping[str, Any], cells: Iterable[int]) -> bool:
    """Compatibility wrapper used by the scheduling algorithms."""
    return check_roster_schedule(data, cells).is_valid


if __name__ == "__main__":
    # Small runnable example. Run: python core/constraint_checker.py
    demo_employees = [
        Employee("NV01", {"Pha chế"}, max_hours_per_week=40),
        Employee("NV02", {"Thu ngân"}, max_hours_per_week=40),
    ]
    demo_shifts = [
        Shift("S01", "2026-12-14", "07:00", "12:00", "Pha chế", 1),
        Shift("S02", "2026-12-14", "12:00", "17:00", "Thu ngân", 1),
    ]
    demo_assignments = [
        Assignment("NV01", "S01"),
        Assignment("NV02", "S02"),
    ]
    report = check_schedule(demo_employees, demo_shifts, demo_assignments)
    print(report.to_dict())
