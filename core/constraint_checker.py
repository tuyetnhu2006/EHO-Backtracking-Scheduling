"""
Constraint checker for the cafe employee scheduling project.

Expected input
--------------
employees:
    Iterable of Employee objects or dictionaries. Required fields:
      id (or employee_id)
      skills: iterable of role names
      max_hours_per_week: optional maximum weekly working hours
      unavailable: optional iterable of dates ("YYYY-MM-DD") or weekday names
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
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from typing import Any, Iterable, Mapping, Optional


@dataclass
class Employee:
    id: str
    skills: set[str] = field(default_factory=set)
    max_hours_per_week: Optional[float] = None
    available: Optional[set[str]] = None
    unavailable: set[str] = field(default_factory=set)
    unavailable_periods: list[Any] = field(default_factory=list)


@dataclass
class Shift:
    id: str
    date: str
    start: str
    end: str
    role: str
    required_staff: int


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
    return date.fromisoformat(str(value)[:10])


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
    return {
        "id": str(employee_id),
        "skills": set(_get(raw, "skills", "positions", default=[]) or []),
        "max_hours": _get(raw, "max_hours_per_week", "max_weekly_hours"),
        "available": _get(raw, "available", "available_days"),
        "unavailable": set(_get(raw, "unavailable", "unavailable_days", default=[]) or []),
        "unavailable_periods": list(_get(raw, "unavailable_periods", default=[]) or []),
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
    required = int(required or 0)
    if required < 0:
        raise ValueError(f"Ca {shift_id}: required_staff không được âm.")
    return {
        "id": str(shift_id),
        "date": _as_date(day),
        "start": start_dt,
        "end": end_dt,
        "role": str(role),
        "required": required,
    }


def _normalize_assignment(raw: Any) -> dict[str, Any]:
    if isinstance(raw, (tuple, list)):
        if len(raw) < 2:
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
        start, end = period[0], period[1]

    def convert(value: Any) -> datetime:
        if isinstance(value, datetime):
            return value
        return datetime.fromisoformat(str(value))

    return convert(start), convert(end)


def _overlap(a_start: datetime, a_end: datetime,
             b_start: datetime, b_end: datetime) -> bool:
    return a_start < b_end and b_start < a_end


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
      2. Minimum rest time between consecutive shifts.
      3. Maximum weekly working hours.
      4. Required staffing for each shift and role.
      5. Employee availability / unavailable periods.
      6. Employee skill matches the assigned role.
      7. (Project representation rule) At most one shift per employee per day.

    Returns a ConstraintReport. A schedule is valid only when no violation
    is reported. Missing staffing is reported after all assignments are read.
    """
    if min_rest_hours < 0:
        raise ValueError("min_rest_hours phải lớn hơn hoặc bằng 0.")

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

        if employee_id not in employee_map:
            violations.append(ConstraintViolation(
                "UNKNOWN_EMPLOYEE",
                f"Không tìm thấy nhân viên '{employee_id}'.",
                employee_id=employee_id,
                shift_id=shift_id,
            ))
            continue
        if shift_id not in shift_map:
            violations.append(ConstraintViolation(
                "UNKNOWN_SHIFT",
                f"Không tìm thấy ca làm '{shift_id}'.",
                employee_id=employee_id,
                shift_id=shift_id,
            ))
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
        assigned_role = assignment["role"] or shift["role"]

        if assigned_role != shift["role"]:
            violations.append(ConstraintViolation(
                "ROLE_MISMATCH",
                f"Vai trò phân công không khớp với vai trò yêu cầu của ca {shift_id}.",
                employee_id=employee_id,
                shift_id=shift_id,
                details={"assigned_role": assigned_role, "required_role": shift["role"]},
            ))

        if employee["skills"] and assigned_role not in employee["skills"]:
            violations.append(ConstraintViolation(
                "SKILL_MISMATCH",
                f"Nhân viên {employee_id} không có kỹ năng '{assigned_role}'.",
                employee_id=employee_id,
                shift_id=shift_id,
                details={"employee_skills": sorted(employee["skills"]), "role": assigned_role},
            ))

        day_iso = shift["date"].isoformat()
        weekday = shift["date"].strftime("%A").lower()
        unavailable = {str(x).lower() for x in employee["unavailable"]}
        available = employee["available"]
        if day_iso.lower() in unavailable or weekday in unavailable:
            violations.append(ConstraintViolation(
                "UNAVAILABLE_DAY",
                f"Nhân viên {employee_id} không thể làm việc vào ngày {day_iso}.",
                employee_id=employee_id,
                shift_id=shift_id,
            ))
        if available is not None:
            available_values = {str(x).lower() for x in available}
            if day_iso.lower() not in available_values and weekday not in available_values:
                violations.append(ConstraintViolation(
                    "NOT_AVAILABLE",
                    f"Nhân viên {employee_id} không đăng ký làm việc vào ngày {day_iso}.",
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
            shifts_by_day: dict[date, list[dict[str, Any]]] = {}
            for shift in ordered:
                shifts_by_day.setdefault(shift["date"], []).append(shift)
            for day, day_shifts in shifts_by_day.items():
                if len(day_shifts) > 1:
                    for extra in day_shifts[1:]:
                        violations.append(ConstraintViolation(
                            "MULTIPLE_SHIFTS_PER_DAY",
                            f"Nhân viên {employee_id} được xếp nhiều hơn một ca trong ngày {day.isoformat()}.",
                            employee_id=employee_id,
                            shift_id=extra["id"],
                            related_shift_id=day_shifts[0]["id"],
                        ))

        for previous, current in zip(ordered, ordered[1:]):
            if _overlap(previous["start"], previous["end"],
                        current["start"], current["end"]):
                violations.append(ConstraintViolation(
                    "SHIFT_OVERLAP",
                    f"Hai ca {previous['id']} và {current['id']} bị trùng thời gian đối với nhân viên {employee_id}.",
                    employee_id=employee_id,
                    shift_id=current["id"],
                    related_shift_id=previous["id"],
                ))
            else:
                rest_hours = (current["start"] - previous["end"]).total_seconds() / 3600.0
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

        max_hours = employee_map[employee_id]["max_hours"]
        if max_hours is not None:
            # The project schedules a one-week horizon; total hours are
            # therefore compared with the employee's configured weekly limit.
            actual = employee_hours[employee_id]
            if actual > float(max_hours):
                violations.append(ConstraintViolation(
                    "MAX_WEEKLY_HOURS",
                    f"Nhân viên {employee_id} được xếp {actual:.2f} giờ, vượt giới hạn {float(max_hours):.2f} giờ/tuần.",
                    employee_id=employee_id,
                    details={"actual_hours": round(actual, 2),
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
