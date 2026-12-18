"""Local, server-rendered shift planner. Run with python gui/algorithm_view.py."""
from copy import deepcopy
from datetime import date, datetime, timedelta
from email.parser import BytesParser
from email.policy import default
from html import escape
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import json
from importlib.util import find_spec
import subprocess
from multiprocessing import get_context
import os
import secrets
import sys
from threading import Event, Thread, Lock, get_ident
from time import monotonic, sleep
import traceback
from urllib.parse import parse_qs, urlsplit

ROOT = Path(__file__).resolve().parents[1]
if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))

from algorithms import backtracking, eho
from core.evaluation import evaluate, check_constraints
from core.data_manager import encode_data, parse_data
from core.validate_data import MAX_BYTES, check


TEMPLATE = ROOT / "Mau_phan_ca.xlsx"
EXCEL = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

SAMPLES = {p.name: p for p in (ROOT / "datasets").glob("*.json")
           if p.stem in ("small", "medium", "large", "difficult") and p.stat().st_size > 0}
PARAMS = {
    "max_states": ("Giới hạn trạng thái", 100000, 1, 1000000),
    "rounds": ("Số vòng lặp", 50, 1, 1000),
    "population": ("Kích thước quần thể", 30, 2, 200),
    "clans": ("Số đàn", 5, 1, 100),
    "alpha": ("Hệ số α", 0.5, 0, 1),
    "beta": ("Hệ số β", 0.1, 0, 1),
    "seed": ("Hạt giống", 42, 0, 2147483647),
}
BT = "Backtracking"
EHO = "EHO"
PRIORITIES = {
    "none": "Không ưu tiên",
    "specialists": "Ít kỹ năng trước",
    "versatile": "Nhiều kỹ năng trước",
    "hours": "Giờ mục tiêu cao",
}


def settings(fields, algo):
    keys = ["max_states"] if algo == BT else list(PARAMS)[1:]
    options = {}
    for k in keys:
        label, default, low, high = PARAMS[k]
        try:
            value = type(default)(fields.get(k, str(default)).replace(",", "."))
            if not low <= value <= high:
                raise ValueError
        except ValueError:
            raise ValueError(f"{label} cần nằm trong khoảng {low} đến {high}.") from None
        options[k] = value
    if algo == BT:
        if fields.get("first", "yes") not in ("yes", "no"):
            raise ValueError("Hãy chọn điều kiện dừng.")
        priority = fields.get("priority", "none")
        if priority not in PRIORITIES:
            raise ValueError("Ưu tiên nhân viên không hợp lệ.")
        options["priority"] = priority
        options["stop_on_first"] = fields.get("first", "yes") == "yes"
    elif options["population"] < 2 * options["clans"]:
        raise ValueError("Mỗi đàn cần ít nhất 2 cá thể. Hãy tăng quần thể hoặc giảm số đàn.")
    return options


def ordered_search(data, priority="none", **options):
    """Change candidate order only. Restore the original employee rows for export."""
    employees = data["employees"]
    indices = list(range(len(employees)))
    if priority == "hours":
        indices.sort(key=lambda i: employees[i]["targetHours"], reverse=True)
    elif priority in ("specialists", "versatile"):
        indices.sort(key=lambda i: len(employees[i]["skills"]), reverse=priority == "versatile")
    elif priority != "none":
        raise ValueError("Ưu tiên nhân viên không hợp lệ.")
    ordered = dict(data, employees=[employees[i] for i in indices])
    result = backtracking.run(ordered, **options)
    cells = list(result["cells"])
    for row, original in enumerate(indices):
        cells[7*original:7*original+7] = result["cells"][7*row:7*row+7]
    result["cells"] = tuple(cells)
    return result


def sample_states(thread_id, counter, done):
    # The team's solver exposes statistics only on return. Read its counter in
    # this isolated worker, without tracing every call or changing the solver.
    frames = getattr(sys, "_current_frames", None)
    if frames is None:
        return
    while not done.wait(0.1):
        frame = frames().get(thread_id)
        while frame and frame.f_code is not backtracking.run.__code__:
            frame = frame.f_back
        if frame is not None:
            stats = frame.f_locals.get("statistics")
            if stats is not None:
                counter.value = stats["states"]
        del frame


def search(data, options, pipe, counter):
    # Backtracking has no cancellation callback. Isolate it so Stop affects only this run.
    with pipe:
        try:
            done = Event()
            Thread(target=sample_states, args=(get_ident(), counter, done), daemon=True).start()
            try:
                result = ordered_search(data, **options)
            finally:
                done.set()
            pipe.send(dict(cells=result["cells"], valid=result["is_valid"],
                           fitness=result["fitness"], seconds=result["runtime"],
                           limit=result["stopped"], **result["statistics"]))
        except RecursionError:
            pipe.send("Lịch quá lớn cho Backtracking. Hãy giảm nhu cầu hoặc dùng EHO.")
        except ValueError as exc:
            pipe.send(str(exc))


def run_search(data, options, stop, report):
    ctx = get_context("spawn")
    counter = ctx.RawValue("i", 0)
    reader, writer = ctx.Pipe(duplex=False)
    with reader, writer:
        process = ctx.Process(target=search, args=(data, options, writer, counter), daemon=True)
        process.start()
        writer.close()
        try:
            while not reader.poll(0.05):
                report(counter.value)
                if stop.is_set():
                    return None
            result = reader.recv()
            if isinstance(result, str):
                raise ValueError(result)
            return result
        finally:
            if process.is_alive():
                process.terminate()
            process.join()


SHIFT_TIMES = {"Sáng": "07:00–15:00", "Chiều": "15:00–22:00"}


def working_data(source, times):
    """Adapt a copy for the planner. Keep the original datasets for experiments."""
    data = deepcopy(source)
    names = {name.casefold(): name for name in times}
    aliases = {}
    for shift in data["shifts"]:
        key = shift["name"].strip().casefold().removeprefix("ca ")
        if key == "tối":
            continue
        if key not in names:
            raise ValueError("Tên ca phải khớp với Quản lý ca làm.")
        aliases[shift["name"]] = names[key]
    data["shifts"] = []
    for name, span in times.items():
        start, end = (int(t.split(":")[0]) for t in span.split("–"))
        data["shifts"].append(dict(name=name, startHour=start, hours=end-start, night=False))
    data["demands"] = [dict(job, shift=aliases[job["shift"]]) for job in data["demands"]
                       if job["shift"] in aliases]
    if not data["demands"]:
        raise ValueError("Cần có nhu cầu ca sáng hoặc ca chiều.")
    for person in data["employees"]:
        person["targetNights"] = 0
        for field in ("wishes", "unavailable"):
            person[field] = [dict(item, shift=aliases[item["shift"]]) if item.get("shift") else item
                             for item in person[field] if not item.get("shift") or item["shift"] in aliases]
    check(data)
    return data


def make_draft(data, result, published, employees, shifts, capacity, weekly_limit):
    start = date.fromisoformat(data["startDate"])
    if start.weekday() != 0:
        raise ValueError("Bản nháp phải bắt đầu từ thứ Hai.")
    if str(start) in published:
        raise ValueError("Tuần này đã công bố. Không thể nhập bản nháp.")
    if not result["valid"] or not check_constraints(data, result["cells"]):
        raise ValueError("Lịch chưa hợp lệ.")
    if {s["name"]: shift_time(s) for s in data["shifts"]} != shifts:
        raise ValueError("Các ca không khớp với Quản lý ca làm.")
    week = {str(start + timedelta(days=d)): {name: [] for name in shifts} for d in range(7)}
    roles = dict(employees)
    seen = set()
    for i, person in enumerate(data["employees"]):
        name = person["name"]
        cells = result["cells"][i*7:i*7+7]
        if sum(j >= 0 for j in cells) > weekly_limit:
            raise ValueError(f"{name} vượt quá {weekly_limit} ca trong tuần.")
        for day, index in zip(week.values(), cells):
            if index < 0:
                continue
            job = data["demands"][index]
            if name in seen or roles.get(name) != job["role"]:
                raise ValueError(f"Kiểm tra tên và vị trí của {name} trong Lịch & kết quả.")
            day[job["shift"]].append(name)
        seen.add(name)
    if any(len(group) != capacity for day in week.values() for group in day.values()):
        raise ValueError(f"Lịch & kết quả cần đúng {capacity} người mỗi ca.")
    return week


class Session:
    def __init__(self, *, embedded=False, times=SHIFT_TIMES):
        self.times = times
        self.embedded = embedded
        self.last = monotonic()
        self.lock = Lock()
        self.stop = Event()
        self.running = False
        self.desktop = None
        self.on_complete = None
        self.clear()
        if "medium.json" in SAMPLES:
            try:
                self.replace(parse_data(SAMPLES["medium.json"].read_bytes()), "medium.json")
            except (ValueError, OSError):
                self.notice = "Không thể đọc medium.json. Hãy chọn tệp khác."

    def clear(self):
        self.logging = False
        self.selected = BT
        self.options = {a: settings({}, a) for a in (BT, EHO)}
        self.replace(None, "")

    def replace(self, data, name):
        if data is not None:
            data = working_data(data, self.times)
        self.stop.clear()
        self.current = None
        self.elapsed = self.completed = self.progress = 0
        self.data, self.name = data, name
        self.results = {}
        self.notice = ""
        self.version = secrets.token_hex(12)

    def sync_staff(self):
        try:
            staff = parse_data((ROOT / "datasets/medium.json").read_bytes())
        except OSError as exc:
            raise ValueError("Không đọc được dữ liệu nhân viên đã lưu.") from exc
        if self.data is None:
            self.replace(staff, "medium.json")
            return
        if any(staff.get(k) != self.data.get(k) for k in ("department", "startDate", "minRestHours")):
            raise ValueError("Danh sách đã lưu khác chi nhánh, tuần hoặc thời gian nghỉ. Hãy chọn medium.json.")
        staff = working_data(staff, self.times)
        if staff["employees"] != self.data["employees"]:
            self.replace(dict(self.data, employees=staff["employees"]), "Đã cập nhật nhân viên")

    def change_week(self, value):
        if self.running or not self.data:
            raise ValueError("Chưa thể đổi tuần xếp ca.")
        if value == self.data["startDate"]:
            return
        try:
            monday = date.fromisoformat(value)
            if monday.weekday() or not 1900 <= monday.year <= 9998:
                raise ValueError
        except (TypeError, ValueError):
            raise ValueError("Hãy chọn tuần bắt đầu từ thứ Hai.") from None
        data = deepcopy(self.data)
        delta = monday - date.fromisoformat(data["startDate"])
        data["startDate"] = monday.isoformat()
        # Day indexes are relative to the week. Keep the same rest interval at its boundary.
        for person in data["employees"]:
            if person.get("previousEnd"):
                end = datetime.fromisoformat(person["previousEnd"])
                person["previousEnd"] = (end + delta).isoformat()
        self.replace(data, self.name)

    def schedule(self, fields):
        if self.data is None:
            raise ValueError("Hãy chọn dữ liệu trước khi chạy.")
        algo = fields.get("algorithm")
        if algo not in (BT, EHO):
            raise ValueError("Chọn thuật toán trước khi chạy.")
        queue = [BT, EHO] if "compare" in fields else [algo]
        options = {}
        for name in queue:
            self.selected = name
            options[name] = settings(fields, name)
        if "week" in fields:
            self.change_week(fields["week"])
        self.selected = algo
        self.options.update(options)
        self.logging = "log" in fields
        self.results = {}
        self.notice = ""
        self.running = True
        self.stop.clear()
        self.current, self.completed, self.progress = queue[0], 0, 0
        self.started = monotonic()
        self.version = secrets.token_hex(12)
        Thread(target=self._work, args=(options,), daemon=True).start()

    def report(self, value):
        with self.lock:
            self.completed += 1
            self.progress = value

    def report_states(self, states):
        with self.lock:
            self.completed = states
            self.progress = 100 * states / self.options[BT]["max_states"]

    def _work(self, options):
        notice = ""
        try:
            for algo, args in options.items():
                with self.lock:
                    self.current, self.completed, self.progress = algo, 0, 0
                if self.stop.is_set():
                    break
                if algo == BT:
                    result = run_search(self.data, args, self.stop, self.report_states)
                else:
                    phase_start = monotonic()
                    run = eho.run(self.data, self.report, self.stop.is_set,
                                  evaluate=evaluate, check_constraints=check_constraints, **args)
                    result = dict(cells=run.best.cells, valid=run.best.valid, fitness=run.best.fitness,
                                  seconds=monotonic()-phase_start, evaluations=run.evaluations,
                                  rounds=len(run.history)-1)
                with self.lock:
                    if self.stop.is_set():
                        break
                    if self.logging:
                        result["log"] = ({"fitness_by_round": run.history} if algo == EHO else
                                         {k: result[k] for k in ("states", "backtracks", "pruned", "assignments_tried")})
                    self.completed = result["states" if algo == BT else "rounds"]
                    self.progress = 100
                    self.results[algo] = dict(result, parameters=args)
        except ValueError as exc:
            notice = str(exc)
        except Exception:
            traceback.print_exc()
            notice = "Không thể hoàn tất lần chạy. Hãy kiểm tra dữ liệu và tham số."
        finally:
            with self.lock:
                self.elapsed = monotonic() - self.started
                self.notice = "Xếp ca đã dừng" if self.stop.is_set() else notice
                self.running = False
                callback = self.on_complete
                payload = {"data": deepcopy(self.data), "results": deepcopy(self.results), "source": self.name}
            if callback and self.results and not self.notice:
                callback(payload)



def shift_time(s):
    return f'{s["startHour"]:02}:00–{(s["startHour"] + s["hours"]) % 24:02}:00'


def weekday(d):
    return "CN" if d.weekday() == 6 else f"Thứ {d.weekday()+2}"


def planner(state, days, edit, values, invalid):
    data = state.data
    jobs = data["demands"]
    headers, totals = [], []
    for i, d in enumerate(days):
        label = f'{weekday(d)}<span>{d:%d/%m}</span>'
        weekend = "weekend" if d.weekday() >= 5 else ""
        headers.append(f'<th scope="col" class="d{i} {weekend}">{label}</th>')
        totals.append(f'<td class="d{i}">{sum(j["counts"][i] for j in jobs)}</td>')
    rows = []
    for shift in data["shifts"]:
        group = [(j, job) for j, job in enumerate(jobs) if job["shift"] == shift["name"]]
        if not group:
            continue
        rows.append("<tbody>")
        for row, (j, job) in enumerate(group):
            rows.append("<tr>")
            if row == 0:
                rows.append(f'''<th class="shift" scope="rowgroup" rowspan="{len(group)}">
                    {escape(shift["name"])}<small>{shift_time(shift)}</small></th>''')
            rows.append(f'<th scope="row">{escape(job["role"])}</th>')
            for i, d in enumerate(days):
                cell = job["counts"][i]
                if edit:
                    key = f"n{j}_{i}"
                    value = escape(values.get(key, str(cell)))
                    focus = 'aria-invalid="true" autofocus aria-describedby="error"' if invalid == (j, i) else ''
                    label = escape(f'{job["role"]} ca {job["shift"]} ngày {d:%d/%m}')
                    cell = (f'<input type="number" name="{key}" value="{value}" min="0" max="200" required '
                            f'{focus} placeholder="0-200" inputmode="numeric" aria-label="{label}">')
                weekend = "weekend" if d.weekday() >= 5 else ""
                rows.append(f'<td class="d{i} {weekend}">{cell}</td>')
            rows.append("</tr>")
        rows.append("</tbody>")
    footer = "" if edit else f'<tfoot><tr><th colspan="2">Tổng lượt làm việc</th>{"".join(totals)}</tr></tfoot>'
    edit_link = '<a class="edit" href="/edit">Chỉnh sửa</a>'
    return f'''<form method="post" action="/save" novalidate>
      <input type="hidden" name="version" value="{state.version}">
      <div class="toolbar"><h2>Nhu cầu nhân sự theo ca</h2>
        {'<a href="/">Hủy</a><button class="primary">Lưu thay đổi</button>' if edit else edit_link}
      </div>
      <div class="scroll"><table class="needs" aria-label="Nhu cầu nhân sự theo ca">
        <thead><tr><th>Ca làm</th><th>Vị trí</th>{"".join(headers)}</tr></thead>
        {"".join(rows)}{footer}</table></div>
      </form>'''


PATHS = {
    "home": "M1 11 12 2l11 9-2 2-2-2v10h-5v-7h-4v7H5V11l-2 2Z",
    "users": "M8 3a4 4 0 1 0 .01 0M1 20v-3q0-5 7-5t7 5v3ZM15 4a3.5 3.5 0 1 1 0 7q3-3 0-7M16 12q7 0 7 5v3h-6v-3q0-3-1-5",
    "calendar": "M4 4h16v17H4zM4 9h16M8 2v4m8-4v4M8 13h1m3 0h1m3 0h1M8 17h1m3 0h1m3 0h1",
    "run": "M5 2.5 22 12 5 21.5Z",
    "list": "M4 4h16v17H4zM8 2v4m8-4v4M4 9h16M8 13h8m-8 4h8",
    "gear": "M9 2h6l1 3 3 1 2 4-2 2 2 3-2 4-3 0-1 3H9l-1-3-3 0-2-4 2-3-2-2 2-4 3-1ZM12 8a4 4 0 1 0 .01 0",
    "data": "M2 5a10 4 0 1 0 20 0 10 4 0 1 0-20 0M2 8q10 6 20 0v4q-10 6-20 0ZM2 14q10 6 20 0v5q-10 7-20 0Z",
    "folder": "M1 6q0-2 2-2h6l3 3h8v2H5L1 19ZM6 10h18l-5 10H2Z",
    "eye": "M1 12Q12-4 23 12 12 28 1 12ZM12 8a4 4 0 1 0 .01 0",
    "tick": "M4 12l5 5L20 6",
    "compare": "M2 8h20M12 4v16M7 20h10M5 8l-4 8q4 4 8 0ZM19 8l-4 8q4 4 8 0Z",
    "chart": "M3 3v18h19M8 16V9m5 7V4m5 12v-5",
    "trophy": "M6 3h12v4q0 8-6 8T6 7ZM6 5H2q0 7 5 7m11-7h4q0 7-5 7m-5 3v5m-5 1h10",
    "export": "M10 3H4v18h13v-5M9 11h13m-5-5 5 5-5 5",
    "clock": "M12 2a10 10 0 1 0 .01 0M12 6v6l4 2",
    "star": "M12 1l3 7 8 1-6 6 2 8-7-4-7 4 2-8-6-6 8-1Z",
    "tree": "M12 4v6M5 18v-6l7-3 7 3v6m-7-8v8",
    "elephant": "M1 21l.8-11Q2 4 8 4h5Q16 1 20 5q2 2 2 6v6q.1 2 2 0v2q-3 3-4-2l-1-5-2 1v7q0 2-4 1l-1-6H8l-2 6H3l.4-7L2 21Z",
    "cup": "M3 10h15q0 9-7 9H9q-6 0-6-9Zm15 1q6-2 4 2-1 2-5 2M1 19q9 5 20 0M9 8C5 4 14 5 11 1M13 8q-1-2 2-4",
}


def icon(key):
    solid = key in ("home", "users", "run", "data", "gear", "folder", "eye", "star", "elephant")
    extra = ""
    if key == "tree":
        extra = "".join(f'<circle cx="{x}" cy="{y}" r="2.6" fill="currentColor" stroke="none"/>'
                        for x, y in ((12, 4), (5, 12), (19, 12), (4, 20), (12, 20), (20, 20)))
    if key == "elephant":
        extra = '<path fill="currentColor" stroke="white" stroke-width=".45" d="M14 3q-6 2-1 8t4-4m1 4 4 2"/><circle cx="19" cy="7" r=".5" fill="white" stroke="none"/>'
    return f'<svg class="{key}" aria-hidden="true" viewBox="0 0 24 24"><path fill-rule="evenodd" fill="{"currentColor" if solid else "none"}" stroke="{"none" if solid else "currentColor"}" d="{PATHS[key]}"/>{extra}</svg>'


PAGES = {"home": (0, "Tổng quan"), "users": (1, "Quản lý nhân viên"),
         "calendar": (2, "Quản lý ca làm"), "run": (None, "Thiết lập & Chạy thuật toán"),
         "list": (3, "Lịch kết quả"), "gear": (4, "Cài đặt")}
DESKTOP = ((ROOT / "main.py").exists() and find_spec("PyQt6") and find_spec("qtawesome"))


def add_algorithm_button(window, on_return):
    """Keep the team's five page indices intact and reuse the existing planner."""
    from PyQt6.QtWidgets import QPushButton
    import qtawesome as qta

    menu = window.sidebar.layout()
    button = QPushButton(" Thiết lập && Chạy\n thuật toán")
    button.setIcon(qta.icon("fa5s.play", color="white"))
    button.setMinimumHeight(window.btn_shift.minimumHeight())
    button.clicked.connect(on_return)
    menu.insertWidget(menu.indexOf(window.btn_schedule), button)
    window.btn_algorithm = button


def sidebar(version):
    links = []
    for key, (index, title) in PAGES.items():
        if index is None:
            links.append(f'<a class="active" href="/">{icon(key)}<span>{title}</span></a>')
        else:
            disabled = '' if DESKTOP else 'disabled title="Cần PyQt6 và qtawesome"'
            links.append(f'<button name="screen" value="{key}" {disabled}>{icon(key)}{title}</button>')
    return f"""<aside><div class="brand">☕ <b>Hệ thống xếp lịch<br>quán cà phê</b></div>
    <iframe name="navigation" title="Điều hướng" hidden></iframe>
    <form method="post" action="/desktop" target="navigation">{version}{"".join(links)}</form>
    <footer>{icon("cup")}<em>“Cùng tối ưu lịch làm,<br>hiệu quả cho mọi ca!”</em></footer></aside>"""


def week_label(start):
    return f"{start:%d/%m/%Y} – {start + timedelta(days=6):%d/%m/%Y}"


def week_picker(data):
    if not data:
        return ""
    start = date.fromisoformat(data["startDate"])
    monday = start - timedelta(days=start.weekday())
    try:
        saved = json.loads((ROOT / "datasets/schedules.json").read_text(encoding="utf-8-sig"))
        published = set(saved["published_weeks"])
    except (OSError, ValueError, KeyError, TypeError):
        published = set()
    weeks = {monday + timedelta(weeks=n) for n in range(-12, 53)}
    weeks.add(start)
    options = []
    for day in sorted(weeks):
        if 1900 <= day.year <= 9998:
            label = week_label(day)
            if str(day) in published:
                label += " · Đã công bố"
            options.append(f'<option value="{day}" {"selected" if day == start else ""}>{label}</option>')
    return f"""<div class="week-picker"><label for="week">Tuần xếp ca</label>
    <select id="week" name="week" form="config">{"".join(options)}</select>
    <button form="config" formaction="/week">Áp dụng</button></div>"""


def files(state, version):
    data = state.data
    disabled = "" if data else "disabled"
    choices = "".join(f'<option {"selected" if n == state.name else ""}>{n}</option>'
                      for n in ("medium.json", "small.json", "large.json", "difficult.json") if n in SAMPLES)
    info = ""
    if data:
        count = sum(sum(job["counts"]) for job in data["demands"])
        info = f'{len(data["employees"])} nhân viên • 7 ngày • {count} lượt làm'
    status = f'<i>{icon("tick")}</i><div><b>Dữ liệu hợp lệ</b><small>Sẵn sàng chạy thuật toán</small></div>' if data else ""
    preview = f'<a class="btn" href="/preview">{icon("eye")}Xem trước dữ liệu</a>' if data else ""
    return f"""<section id="input" {"inert" if state.running else ""}><div class="input-head"><h2><i>1</i>Chọn dữ liệu đầu vào</h2>{week_picker(data)}</div>
    <div class="data-row"><div class="source">{icon("data")}<div>Dataset hiện tại
    <strong>{escape(state.name or "Chưa chọn tệp")}</strong><small>{info}</small></div>
    <button popovertarget="upload">{icon("folder")}{"Chọn file khác" if data else "Chọn tệp"}</button></div>
    <div class="valid">{status}{preview}</div></div>
    <div id="upload" popover><h3>Chọn dữ liệu đầu vào</h3>
    <form action="/sample" method="post">{version}<label>Dữ liệu mẫu<select name="sample">{choices}</select></label>
    <button>Dùng mẫu</button></form>
    <a href="/staff">Cập nhật từ Quản lý nhân viên</a>
    <form action="/import" method="post" enctype="multipart/form-data">{version}
    <label>Phần cần nhập<select name="section"><option value="all">Toàn bộ dữ liệu</option>
    <option value="staff" {disabled}>Nhân viên và đăng ký</option>
    <option value="shifts" {disabled}>Ca làm việc và nhu cầu</option></select></label>
    <label>Tệp Excel hoặc JSON (tối đa 1 MB)<input type="file" name="file" accept=".xlsx,.json" required></label>
    <div class="bar"><a href="/template">Tải mẫu Excel</a><button type="button" popovertarget="upload">Hủy</button>
    <button class="primary">Nhập dữ liệu</button></div></form></div></section>"""


def controls(state, version, values):
    def field(name):
        label, default, low, high = PARAMS[name]
        algo = BT if name == "max_states" else EHO
        value = escape(str(values.get(name, state.options[algo][name])))
        step = "any" if type(default) is float else 1
        return f'<label>{label}<input name="{name}" type="number" min="{low}" max="{high}" step="{step}" value="{value}" placeholder="{low}-{high}" required></label>'

    def card(key, image, description):
        checked = "checked" if key == state.selected else ""
        return f"""<label class="choice"><input type="radio" id="{key}" name="algorithm" value="{key}" {checked}>
        {icon(image)}<span><b>{key}</b>{description}</span><small>Được chọn</small></label>"""

    no = "selected" if values.get("first", "yes" if state.options[BT]["stop_on_first"] else "no") == "no" else ""
    disabled = "disabled" if not state.data or state.running else ""
    priority = values.get("priority", state.options[BT]["priority"])
    choices = "".join(f'<option value="{k}" {"selected" if priority == k else ""}>{label}</option>'
                      for k, label in PRIORITIES.items())
    actions = f"""<button class="primary" {disabled}>{icon("run")}Chạy thuật toán</button>
        <button name="compare" {disabled}>{icon("compare")}So sánh EHO và Backtracking</button>
        <label class="log"><input type="checkbox" name="log" {"checked" if state.logging else ""}>
        Ghi log chi tiết <abbr title="Lưu tham số, thời gian và các bước chạy vào kết quả JSON">ⓘ</abbr></label>"""
    if state.running:
        actions = ('<button class="danger" formaction="/stop">Dừng xếp ca</button>'
                   '<button disabled>So sánh EHO và Backtracking</button>')
    return f"""<form id="config" method="post" action="/run" novalidate>{version}
    <section {"inert" if state.running else ""}><h2><i>2</i>Chọn thuật toán</h2><div class="cards">
    {card(BT, "tree", "Tìm kiếm có quay lui, kiểm tra ràng buộc")}
    {card(EHO, "elephant", "Elephant Herding Optimization<br>(Thuật toán bầy voi)")}</div></section>
    <section class="params" {"inert" if state.running else ""}><h2><span>3.</span> Tham số thuật toán</h2>
    <label class="switch bt" for="Backtracking">Backtracking</label>
    <div class="fields bt">{field("max_states")}
    <label>Dừng khi tìm thấy nghiệm đầu tiên<select name="first"><option value="yes">Có</option>
    <option value="no" {no}>Không</option></select></label>
    <label>Ưu tiên nhân viên<select name="priority">{choices}</select></label>
    <small>Thứ tự tìm kiếm: xét ca có ít ứng viên trước.</small></div>
    <label class="switch eho" for="EHO">EHO</label>
    <div class="fields eho">{field("rounds")}{field("population")}{field("clans")}</div>
    <details class="advanced"><summary>Tùy chọn nâng cao</summary>
    <div class="fields"><small>Tham số EHO</small>{field("alpha")}{field("beta")}{field("seed")}</div></details></section>
    <section id="run"><h2><i>4</i>Thực thi</h2><div class="bar">{actions}</div></section></form>"""



def roster(data, result):
    start = date.fromisoformat(data["startDate"])
    rows = []
    for i, employee in enumerate(data["employees"]):
        days = {}
        for d, index in enumerate(result["cells"][i*7:i*7+7]):
            job = data["demands"][index] if index >= 0 else None
            days[str(start + timedelta(days=d))] = f'{job["shift"]} · {job["role"]}' if job else "Nghỉ"
        rows.append(dict(id=employee["id"], name=employee["name"], days=days))
    return rows


def progress(state):
    if state.running:
        title = f"Đang chạy {state.current}"
    elif state.stop.is_set():
        title = "Đã dừng"
    elif state.notice:
        title = "Lỗi"
    else:
        title = "Hoàn tất" if state.results else "Chưa chạy"
    elapsed = monotonic() - state.started if state.running else state.elapsed
    percent = state.progress
    display = f"{percent:.2f}".rstrip("0").rstrip(".")
    if 0 < percent < 0.01:
        display = "&lt;0,01"
    elif percent < 100 and display == "100":
        display = "&gt;99,99"
    else:
        display = display.replace(".", ",")
    metric, detail = "Trạng thái đã duyệt", "0"
    if state.current == EHO:
        metric = "Số vòng đã chạy"
        detail = f'{state.completed:,} / {state.options[EHO]["rounds"]:,}'
    elif state.current == BT:
        detail = f'{state.completed:,} / {state.options[BT]["max_states"]:,}'
    return f"""<div class="sample"><div>Trạng thái <b>{title}</b></div>
    <div>Tiến độ <span>{display}%<progress aria-label="Tiến độ" max="100" value="{percent}"></progress></span></div>
    <div>Thời gian đã chạy <span>{int(elapsed)//3600:02}:{int(elapsed)//60%60:02}:{int(elapsed)%60:02}</span></div>
    <div>{metric} <span>{detail}</span></div></div>"""


def results(state, version):
    def metric(key, label, fmt):
        cells = "".join(f'<td>{fmt(state.results[a]) if a in state.results else ""}</td>' for a in (BT, EHO))
        return f'<tr><td>{icon(key)}{label}</td>{cells}</tr>'

    stats = metric("clock", "Runtime", lambda r: f'{r["seconds"]:.4f} s')
    stats += metric("star", "Fitness", lambda r: f'{r["fitness"]:g}')
    stats += metric("tick", "Lịch hợp lệ", lambda r: '<b class="ok">✓ Có</b>' if r["valid"] else '<b class="error">Không</b>')
    stats += metric("tree", "Trạng thái đã duyệt", lambda r: str(r.get("states", "")))
    schedules = exports = status = ""
    for name, r in state.results.items():
        people = roster(state.data, r)
        heads = "".join(f"<th>{day[8:]}/{day[5:7]}</th>" for day in people[0]["days"])
        body = "".join('<tr><th>'+escape(p["name"])+'</th>'+''.join(
            f'<td>{escape(v)}</td>' for v in p["days"].values())+'</tr>' for p in people)
        detail = f'{r["backtracks"]:,} lần quay lui' if name == BT else f'{r["rounds"]} vòng · {r["evaluations"]:,} lần đánh giá'
        schedules += f"""<details class="schedule"><summary>Xem lịch {name} · {detail}</summary>
        <div class="scroll"><table><thead><tr><th>Nhân viên</th>{heads}</tr></thead><tbody>{body}</tbody></table></div></details>"""
        if state.embedded and not state.running and r["valid"]:
            schedules += f"""<form method="post" action="/draft">{version}
            <button name="algorithm" value="{name}">Nhập bản nháp {name} vào Lịch &amp; kết quả</button></form>"""
        exports += f'<a href="/result/{name}">{name} · JSON</a>'
    if state.results and not state.running:
        if not state.notice:
            valid = all(r["valid"] for r in state.results.values())
            reason = "Đã tìm được lịch phân ca hợp lệ." if valid else "Có lịch chưa đáp ứng ràng buộc."
            if state.results.get(BT, {}).get("limit"):
                reason = "Backtracking đạt giới hạn trạng thái. " + reason
            status = f"""<div class="{'ok' if valid else 'error'}">
            {icon("tick") if valid else ""}<b>{"Chạy thành công!" if valid else "Cần kiểm tra"}</b></div>
            <p>{reason}</p>"""
        status += f'<button popovertarget="export">{icon("export")}Xuất kết quả ⌄</button><div id="export" popover>{exports}</div>'
    period = " · " + week_label(date.fromisoformat(state.data["startDate"])) if state.results or state.running else ""
    return f"""<section id="results"><h2><i>5</i>Kết quả thực thi{period}</h2><div class="panels">
    <div><h3>{icon("trophy")}Kết quả so sánh</h3><div class="scroll"><table>
    <thead><tr><th>Chỉ số</th><th>Backtracking</th><th>EHO</th></tr></thead>
    <tbody>{stats}</tbody></table></div></div><div class="status">{status}</div>
    <div class="timeline"><h3>{icon("chart")}Tiến trình chạy</h3>
    <div class="live" aria-live="polite">{progress(state)}{'<!--progress-->' if state.running else ""}</div></div>
</div>{schedules}</section>"""


def page(state, path="/", error="", values=None, invalid=None):
    data = state.data
    version = f'<input type="hidden" name="version" value="{state.version}">'
    message = error or state.notice
    alert = f'<p class="error" id="error" role="alert">{escape(message)}</p>' if message else ""
    if path == "/staff" and not state.running:
        content = f"""<section><h2>Nhân viên và đăng ký</h2>
        <p>Dùng danh sách đã lưu trong Quản lý nhân viên. Nếu danh sách thay đổi, kết quả cũ sẽ được xóa.
        Nhu cầu từng ca vẫn được giữ lại.</p>
        <form class="bar" method="post" action="/staff">{version}
        <button class="primary">Cập nhật nhân viên</button><a href="/">Quay lại</a></form></section>"""
    elif path in ("/preview", "/edit") and data and not state.running:
        days = [date.fromisoformat(data["startDate"]) + timedelta(days=i) for i in range(7)]
        content = f"""<section><div class="bar"><a href="/">← Quay lại</a><b>{escape(state.name)}</b>
        <a href="/download">Lưu dữ liệu JSON</a><button popovertarget="reset">Xóa dữ liệu</button></div>
        <form id="reset" popover method="post" action="/clear">{version}
        <h3>Xóa dữ liệu trong phiên này?</h3><p>Tệp trên máy vẫn được giữ nguyên.</p>
        <button type="button" popovertarget="reset">Hủy</button> <button class="danger">Xác nhận xóa</button>
        </form>{alert}{planner(state, days, path == "/edit", values or {}, invalid)}</section>"""
    else:
        content = alert + files(state, version) + controls(state, version, values or {}) + results(state, version)
    navigation = "" if state.embedded else sidebar(version)
    return f"""<!doctype html><html lang="vi"><head><meta charset="utf-8">
      <meta name="viewport" content="width=device-width, initial-scale=1">
      <link rel="stylesheet" href="/app.css"><link rel="icon" href="data:,">
      <title>Thiết lập &amp; Thực thi Thuật toán</title></head>
      <body class="{'busy' if state.running else ''}">{navigation}<main>
      <header><i>{icon("run")}</i><div><h1>Thiết lập &amp; Thực thi Thuật toán</h1>
      So sánh hiệu suất giữa Backtracking và Elephant Herding Optimization (EHO)</div></header>
      {content}</main></body></html>"""



sessions = {}
session_lock = Lock()


def upload(content_type, body):
    if not content_type.startswith("multipart/form-data"):
        raise ValueError("Hãy chọn tệp dữ liệu.")
    mail = BytesParser(policy=default).parsebytes(b"Content-Type: " + content_type.encode() + b"\r\n\r\n" + body)
    fields = {}
    for part in mail.iter_parts():
        name = part.get_param("name", header="content-disposition")
        if name in ("version", "section", "file"):
            if name == "file":
                fields["filename"] = Path(part.get_filename() or "Dữ liệu").name[:120]
            raw = part.get_payload(decode=True) or b""
            fields[name] = raw if name == "file" else raw.decode("utf-8", errors="replace")
    if not fields.get("file"):
        raise ValueError("Hãy chọn tệp có dữ liệu.")
    return fields


def form_values(raw):
    return {key: values[-1] for key, values in parse_qs(raw, keep_blank_values=True, max_num_fields=300).items()}


class Web(BaseHTTPRequestHandler):
    def reply(self, body, kind="text/html; charset=utf-8", code=200, redirect=None, stream=False):
        if isinstance(body, str):
            body = body.encode()
        self.send_response(code)
        self.send_header("Content-Type", kind)
        if not stream:
            self.send_header("Content-Length", str(len(body)))
        else:
            self.close_connection = True
            self.send_header("Connection", "close")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'self'; "
                         "img-src data:; frame-src 'self'; form-action 'self'; frame-ancestors 'none'")
        if redirect:
            self.send_header("Location", redirect)
        if kind == "application/json":
            filename = "ket-qua-" + self.path.split("?")[0][8:] if self.path.startswith("/result/") else "du-lieu-phan-ca"
            self.send_header("Content-Disposition", f'attachment; filename="{filename}.json"')
        if kind == EXCEL:
            self.send_header("Content-Disposition", 'attachment; filename="Mau_phan_ca.xlsx"')
        if self.new_cookie:
            self.send_header("Set-Cookie", f"roster={self.new_cookie}; Path=/; HttpOnly; SameSite=Strict")
        self.end_headers()
        self.wfile.write(body)

    def stream_progress(self, state, version, html):
        """Send measured progress in a single response without holding the session lock."""
        head, tail = html.split("<!--progress-->", 1)
        try:
            self.reply(head, stream=True)
            while True:
                with state.lock:
                    if state.version != version or not state.running:
                        break
                    update = progress(state)
                self.wfile.write(update.encode())
                self.wfile.flush()
                sleep(0.2)
            self.wfile.write(('<meta http-equiv="refresh" content="0;url=/?done=1#results">' + tail).encode())
        except ConnectionError:
            pass

    def session(self):
        cookies = SimpleCookie(self.headers.get("Cookie", ""))
        token = cookies["roster"].value if "roster" in cookies else None
        with session_lock:
            now = monotonic()
            for key, state in list(sessions.items()):
                if not state.running and now - state.last > 3600:
                    del sessions[key]
            if token not in sessions:
                token = self.new_cookie = secrets.token_urlsafe(24)
                sessions[token] = Session(embedded=self.server.embedded, times=self.server.times)
            sessions[token].last = now
            return sessions[token]

    def handle_page(self):
        host = self.headers.get("Host")
        port = self.server.server_port
        if host not in (f"127.0.0.1:{port}", f"localhost:{port}") or self.headers.get("Origin", f"http://{host}") != f"http://{host}":
            return self.send_error(403)
        self.new_cookie = None
        url = urlsplit(self.path)
        path = url.path
        if path == "/app.css":
            return self.reply((ROOT / "wwwroot/app.css").read_bytes(), "text/css; charset=utf-8")
        if path == "/template" and self.command == "GET":
            return self.reply(TEMPLATE.read_bytes(), EXCEL)
        state = self.session()
        state.on_complete = getattr(self.server, "on_algorithm_complete", None)
        if self.command == "GET" and path in ("/", "/edit", "/preview"):
            with state.lock:
                html = page(state, path)
                version = state.version
                running = state.running
            if running:
                return self.stream_progress(state, version, html)
            return self.reply(html)
        with state.lock:
            if self.command == "GET":
                if path.startswith("/result/") and path[8:] in state.results:
                    name = path[8:]
                    result = state.results[name]
                    payload = dict(algorithm=name, source=state.name, **result, schedule=roster(state.data, result))
                    return self.reply(json.dumps(payload, ensure_ascii=False, indent=2), "application/json")
                if path == "/download" and state.data is None:
                    return self.reply("", code=303, redirect="/")
                if path == "/download":
                    return self.reply(encode_data(state.data), "application/json")
                return self.send_error(404)
            if path not in ("/run", "/stop", "/save", "/import", "/clear", "/sample", "/desktop", "/staff", "/draft", "/week"):
                return self.send_error(404)
            if not self.headers.get("Content-Length", "").isdigit():
                return self.send_error(411)
            length = int(self.headers["Content-Length"])
            if length > MAX_BYTES + 4096:
                return self.reply(page(state, error="Vui lòng chọn tệp tối đa 1 MB."), code=413)
            body = self.rfile.read(length)
            fields = {}
            try:
                fields = (upload(self.headers.get("Content-Type", ""), body) if path == "/import"
                          else form_values(body.decode("utf-8", errors="replace")))
                if fields.get("version") != state.version:
                    return self.reply(page(state, error="Dữ liệu đã thay đổi. Kiểm tra lại tuần làm việc."), code=409)
                if path == "/draft":
                    name = fields.get("algorithm")
                    if not state.embedded or state.running or name not in state.results:
                        return self.send_error(409)
                    self.server.request_draft(state, name, state.version)
                    return self.reply("", code=204)
                if path == "/desktop":
                    key = fields.get("screen")
                    if state.embedded or not DESKTOP or key not in PAGES or key == "run":
                        return self.send_error(404)
                    if state.desktop is not None and state.desktop.poll() is None:
                        return self.reply(page(state, error="Cửa sổ quản lý đang mở. Hãy chuyển sang cửa sổ đó."), code=409)
                    state.desktop = subprocess.Popen(
                        [sys.executable, "-B", str(Path(__file__).resolve()), "--screen", key],
                        cwd=ROOT,
                    )
                    return self.reply("", code=204)
                if state.data is None and path not in ("/sample", "/staff") and (path != "/import" or fields.get("section") != "all"):
                    raise ValueError("Vui lòng nhập toàn bộ dữ liệu trước.")
                if path == "/stop":
                    if state.running:
                        state.stop.set()
                elif not state.running:
                    if path == "/week":
                        state.change_week(fields.get("week"))
                        if fields.get("algorithm") in (BT, EHO):
                            state.selected = fields["algorithm"]
                        state.logging = "log" in fields
                        return self.reply(page(state, values=fields))
                    elif path == "/staff":
                        state.sync_staff()
                    elif path == "/sample":
                        sample = SAMPLES.get(fields.get("sample"))
                        if not sample or not sample.exists():
                            raise ValueError("Không tìm thấy tệp mẫu.")
                        state.replace(parse_data(sample.read_bytes()), sample.name)
                    elif path == "/import":
                        section = fields.get("section")
                        data = parse_data(fields["file"], section=section, current=state.data,
                                          excluded_shifts=("tối", "ca tối"))
                        state.replace(data, fields["filename"] if section == "all" else "Dữ liệu đã ghép")
                    elif path == "/clear":
                        state.clear()
                    elif path == "/run":
                        state.schedule(fields)
                    else:
                        updated = deepcopy(state.data)
                        for j, job in enumerate(updated["demands"]):
                            for day in range(7):
                                value = fields.get(f"n{j}_{day}", "")
                                if not value.isdecimal() or len(value) > 3 or int(value) > 200:
                                    dt = date.fromisoformat(updated["startDate"]) + timedelta(days=day)
                                    message = f'{job["role"]} ca {job["shift"]} ngày {dt:%d/%m} cần từ 0 đến 200 người.'
                                    return self.reply(page(state, "/edit", message, fields, (j, day)), code=400)
                                job["counts"][day] = int(value)
                        try:
                            state.replace(updated, state.name + " (đã sửa)" if not state.name.endswith("(đã sửa)") else state.name)
                        except ValueError as exc:
                            return self.reply(page(state, "/edit", str(exc), fields), code=400)
            except ValueError as exc:
                return self.reply(page(state, error=str(exc), values=fields if path == "/run" else None), code=400)
            self.reply("", code=303, redirect="/?running=1#results" if path in ("/run", "/stop") else "/")

    do_GET = do_POST = handle_page


class LocalServer(ThreadingHTTPServer):
    # On Windows, SO_REUSEADDR can direct requests to an older copy of the app.
    allow_reuse_address = False
    embedded = False
    times = SHIFT_TIMES



# Desktop view uses native Qt widgets, without requiring PyQt6-WebEngine.
# The existing HTTP planner above remains usable as a standalone program.
try:
    from PyQt6.QtCore import Qt, QTimer, pyqtSignal, QObject, QEvent
    from PyQt6.QtWidgets import (
        QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QGroupBox, QLabel,
        QComboBox, QSpinBox, QDoubleSpinBox, QCheckBox, QPushButton,
        QTableWidget, QTableWidgetItem, QHeaderView, QFileDialog, QAbstractSpinBox,
        QMessageBox, QScrollArea, QAbstractItemView,
    )
except ImportError:
    pass
else:
    class _AlgorithmSpinArrows(QObject):
        """Small, integrated up/down controls inside the numeric input."""
        def __init__(self, spin):
            super().__init__(spin)
            self.spin = spin
            spin.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
            self.up = QPushButton("⌃", spin)
            self.down = QPushButton("⌄", spin)
            self.up = QPushButton("⌃", spin)
            self.down = QPushButton("⌄", spin)
            for button in (self.up, self.down):
                button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
                button.setCursor(Qt.CursorShape.PointingHandCursor)
                button.setStyleSheet("""
                    QPushButton { color:#355a90; background:#f1f5fc;
                        border:0; border-left:1px solid #d5dfed;
                        border-radius:0; font-size:15px; font-weight:600; padding:0; }
                    QPushButton:hover { color:#1d4fc1; background:#dfebfc; }
                    QPushButton:pressed { background:#c9dcf8; }
                    QPushButton:disabled { color:#a5b2c5; background:#f7f9fc; }
                """)
            self.up.clicked.connect(spin.stepUp)
            self.down.clicked.connect(spin.stepDown)
            spin.valueChanged.connect(self.refresh)
            spin.installEventFilter(self)
            self.refresh()
            self.place()

        def place(self):
            width = 23
            height = max(28, self.spin.height() - 4)
            x = max(0, self.spin.width() - width - 3)
            y = (self.spin.height() - height) // 2
            upper = height // 2
            self.up.setGeometry(x, y, width, upper)
            self.down.setGeometry(x, y + upper, width, height - upper)
            self.up.raise_()
            self.down.raise_()

        def eventFilter(self, watched, event):
            if watched is self.spin and event.type() == QEvent.Type.Resize:
                self.place()
            return False

        def refresh(self, *_):
            self.up.setEnabled(self.spin.value() < self.spin.maximum())
            self.down.setEnabled(self.spin.value() > self.spin.minimum())

    class AlgorithmPage(QWidget):
        result_ready = pyqtSignal(object)
        generated = pyqtSignal(object)  # Preview result in other pages automatically.

        def __init__(self, on_complete=None, parent=None):
            super().__init__(parent)
            if on_complete is not None:
                self.result_ready.connect(on_complete)
            self.state = Session(embedded=True)
            self.state.on_complete = None  # Only apply a schedule when requested.
            self._last_running = False
            self._build()
            self._update_data()
            self.timer = QTimer(self)
            self.timer.setInterval(250)
            self.timer.timeout.connect(self._refresh)
            self.timer.start()

        def _build(self):
            self.setObjectName("AlgorithmDesktopPage")
            self.setStyleSheet("""
                #AlgorithmDesktopPage { background:#eef2f7; color:#22304b; }
                QGroupBox { background:white; border:1px solid #dce3ed;
                            border-radius:10px; margin-top:12px; padding:14px; font-weight:600; color:#22304b; }
                QGroupBox::title { subcontrol-origin:margin; left:15px; padding:0 6px; color:#1f2f55; background:#eef2f7; }
                QLabel { color:#22304b; }
                QPushButton { border-radius:6px; padding:9px 15px;
                              background:#e1e9f5; color:#172554; }
                QPushButton:hover { background:#c9dcf6; }
                QPushButton:disabled { color:#8a94a5; background:#eef1f4; }
                QPushButton#RunButton, QPushButton#ApplyButton {
                    background:#285ac7; color:white; font-weight:600; }
                QPushButton#RunButton:hover, QPushButton#ApplyButton:hover { background:#1849a7; }
                QComboBox, QSpinBox, QDoubleSpinBox {
                    border:1px solid #c9d3e0; border-radius:5px; padding:6px;
                    background:white; color:#22304b; min-height:22px; }
                QComboBox QAbstractItemView { background:#ffffff; color:#182b4d;
                    selection-background-color:#d6e6ff; selection-color:#102e60; }
                QCheckBox { color:#22304b; }
                QTableWidget { background:white; color:#22304b; gridline-color:#e5eaf1; }
                QHeaderView::section { background:#e9eff9; color:#1f2f55;
                                       padding:7px; border:1px solid #d7e0ee; }
            """)
            outer = QVBoxLayout(self)
            outer.setContentsMargins(18, 14, 18, 14)
            outer.setSpacing(12)
            title = QLabel("Thiết lập & thực thi thuật toán")
            title.setStyleSheet("font-size:25px; font-weight:700; color:#1f1d5a;")
            outer.addWidget(title)

            data_box = QGroupBox("1. Dữ liệu đầu vào")
            data_row = QHBoxLayout(data_box)
            self.source = QComboBox()
            for name in ("medium.json", "small.json", "large.json", "difficult.json"):
                if name in SAMPLES:
                    self.source.addItem(name)
            self.source.setMinimumWidth(170)
            load_button = QPushButton("Tải dữ liệu mẫu")
            load_button.clicked.connect(self._load_sample)
            import_button = QPushButton("Nhập Excel / JSON")
            import_button.clicked.connect(self._load_file)
            self.data_label = QLabel()
            self.data_label.setWordWrap(True)
            data_row.addWidget(self.source)
            data_row.addWidget(load_button)
            data_row.addWidget(import_button)
            data_row.addWidget(self.data_label, 1)
            outer.addWidget(data_box)

            opts = QGroupBox("2. Thuật toán và tham số")
            grid = QGridLayout(opts)
            grid.setContentsMargins(18, 24, 18, 18)
            grid.setHorizontalSpacing(16)
            grid.setVerticalSpacing(11)
            for col in (1, 3, 5):
                grid.setColumnStretch(col, 1)
            for row_index in range(4):
                grid.setRowMinimumHeight(row_index, 44)

            self.algorithm = QComboBox()
            self.algorithm.addItems((BT, EHO))
            self.algorithm.setMinimumHeight(36)
            self.algorithm.setMinimumHeight(36)
            grid.addWidget(QLabel("Thuật toán"), 0, 0)
            grid.addWidget(self.algorithm, 0, 1)
            self.compare = QCheckBox("So sánh cả hai")
            grid.addWidget(self.compare, 0, 2, 1, 2)

            self.fields = {}
            names = ("max_states", "rounds", "population", "clans", "alpha", "beta", "seed")
            for i, key in enumerate(names):
                label, default_value, low, high = PARAMS[key]
                widget = QDoubleSpinBox() if type(default_value) is float else QSpinBox()
                widget.setRange(low, high)
                if type(default_value) is float:
                    widget.setDecimals(3)
                    widget.setSingleStep(0.05)
                widget.setValue(default_value)
                widget.setMinimumWidth(100)
                widget.setMaximumWidth(285)
                self.fields[key] = widget
                row = 1 + i // 3
                column = 2 * (i % 3)
                row = 1 + i // 3
                column = 2 * (i % 3)
                grid.addWidget(QLabel(label), row, column)
                grid.addWidget(self._spin_control(widget), row, column + 1)


            self.priority = QComboBox()
            for key, label in PRIORITIES.items():
                self.priority.addItem(label, key)
            self.priority.setMinimumHeight(36)
            grid.addWidget(QLabel("Ưu tiên Backtracking"), 3, 2)
            grid.addWidget(self.priority, 3, 3)
            self.first = QCheckBox("Dừng ở nghiệm đầu tiên")
            self.priority.setMinimumHeight(36)
            grid.addWidget(QLabel("Ưu tiên Backtracking"), 3, 2)
            grid.addWidget(self.priority, 3, 3)
            self.first = QCheckBox("Dừng ở nghiệm đầu tiên")
            self.first.setChecked(True)
            grid.addWidget(self.first, 3, 4, 1, 2)
            grid.addWidget(self.first, 3, 4, 1, 2)
            outer.addWidget(opts)

            action_row = QHBoxLayout()
            self.run_button = QPushButton("▶  Chạy thuật toán")
            self.run_button.setObjectName("RunButton")
            self.run_button.clicked.connect(self._run)
            self.stop_button = QPushButton("Dừng")
            self.stop_button.setEnabled(False)
            self.stop_button.clicked.connect(self.state.stop.set)
            self.status = QLabel("Chưa chạy thuật toán.")
            self.status.setWordWrap(True)
            action_row.addWidget(self.run_button)
            action_row.addWidget(self.stop_button)
            action_row.addWidget(self.status, 1)
            outer.addLayout(action_row)

            result_box = QGroupBox("3. Kết quả phân ca")
            result_layout = QVBoxLayout(result_box)
            header = QHBoxLayout()
            self.result_selector = QComboBox()
            self.result_selector.currentIndexChanged.connect(self._draw_result)
            self.metrics = QLabel("Chưa có kết quả.")
            self.metrics.setWordWrap(True)
            self.apply_button = QPushButton("Áp dụng lịch vào Lịch & kết quả")
            self.apply_button.setObjectName("ApplyButton")
            self.apply_button.clicked.connect(self._apply)
            self.apply_button.setEnabled(False)
            header.addWidget(QLabel("Xem kết quả:"))
            header.addWidget(self.result_selector)
            header.addWidget(self.metrics, 1)
            header.addWidget(self.apply_button)
            result_layout.addLayout(header)
            self.table = QTableWidget(0, 8)
            self.table.setHorizontalHeaderLabels(["Nhân viên", "Thứ 2", "Thứ 3", "Thứ 4", "Thứ 5", "Thứ 6", "Thứ 7", "CN"])
            self.table.verticalHeader().hide()
            self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
            self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
            self.table.setAlternatingRowColors(True)
            result_layout.addWidget(self.table)
            outer.addWidget(result_box, 1)

        @staticmethod
        def _spin_control(spin):
            spin.setMinimumHeight(36)
            spin.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
            spin.setStyleSheet("QSpinBox, QDoubleSpinBox { padding-right:29px; }")
            spin._arrow_controls = _AlgorithmSpinArrows(spin)
            return spin

        def _update_data(self):
            data = self.state.data
            if data:
                self.data_label.setText(f'{self.state.name} | {len(data["employees"])} nhân viên | Tuần {data["startDate"]}')
            else:
                self.data_label.setText(self.state.notice or "Chưa có dữ liệu hợp lệ.")
            self.run_button.setEnabled(bool(data) and not self.state.running)

        def _load_sample(self):
            name = self.source.currentText()
            if not name:
                return
            try:
                self.state.replace(parse_data(SAMPLES[name].read_bytes()), name)
            except (ValueError, OSError) as exc:
                QMessageBox.warning(self, "Lỗi dữ liệu", str(exc))
            self._clear_results()
            self._update_data()

        def _load_file(self):
            filename, _ = QFileDialog.getOpenFileName(self, "Nhập dữ liệu phân ca", str(ROOT),
                                                        "Dữ liệu (*.json *.xlsx)")
            if not filename:
                return
            try:
                name = Path(filename).name
                self.state.replace(parse_data(Path(filename).read_bytes()), name)
            except (ValueError, OSError) as exc:
                QMessageBox.warning(self, "Lỗi dữ liệu", str(exc))
            self._clear_results()
            self._update_data()

        def _clear_results(self):
            self.result_selector.blockSignals(True)
            self.result_selector.clear()
            self.result_selector.blockSignals(False)
            self.table.setRowCount(0)
            self.metrics.setText("Chưa có kết quả.")
            self.apply_button.setEnabled(False)

        def _run(self):
            fields = {name: str(widget.value()) for name, widget in self.fields.items()}
            fields.update(algorithm=self.algorithm.currentText(),
                          first="yes" if self.first.isChecked() else "no",
                          priority=self.priority.currentData())
            if self.compare.isChecked():
                fields["compare"] = "1"
            try:
                self.state.schedule(fields)
            except ValueError as exc:
                QMessageBox.warning(self, "Không thể chạy", str(exc))
                return
            self._clear_results()
            self._last_running = True
            self.run_button.setEnabled(False)
            self.stop_button.setEnabled(True)
            self.status.setText("Đang thực thi...")

        def _refresh(self):
            state = self.state
            with state.lock:
                running = state.running
                current = state.current
                percent = state.progress
                elapsed = monotonic() - state.started if running else state.elapsed
                notice = state.notice
                done = set(state.results)
            if running:
                self.status.setText(f"Đang chạy {current} | {percent:.1f}% | {elapsed:.1f} giây")
            if self._last_running and not running:
                self.status.setText(notice or ("Đã hoàn tất." if done else "Không có kết quả."))
                self.stop_button.setEnabled(False)
                self._update_data()
                self.result_selector.blockSignals(True)
                self.result_selector.clear()
                for name in (BT, EHO):
                    if name in done:
                        self.result_selector.addItem(name)
                self.result_selector.blockSignals(False)
                self._draw_result()
                if not notice:
                    with state.lock:
                        valid_results = {
                            name: deepcopy(result) for name, result in state.results.items()
                            if result.get("valid") and result.get("cells")
                        }
                        exported_data = deepcopy(state.data)
                        source = state.name
                    if valid_results and exported_data:
                        self.generated.emit({"data": exported_data,
                                             "results": valid_results, "source": source})
            self._last_running = running

        def _draw_result(self, *_):
            name = self.result_selector.currentText()
            with self.state.lock:
                r = deepcopy(self.state.results.get(name))
                data = deepcopy(self.state.data)
            if not r or not data:
                self.table.setRowCount(0)
                self.apply_button.setEnabled(False)
                return
            quality = "Hợp lệ" if r.get("valid") else "Chưa hợp lệ"
            extra = f'{r.get("states", 0):,} trạng thái' if name == BT else f'{r.get("rounds", 0):,} vòng, {r.get("evaluations", 0):,} lượt đánh giá'
            self.metrics.setText(f'{quality} | Fitness: {r["fitness"]:g} | {r["seconds"]:.3f}s | {extra}')
            people = data["employees"]
            jobs = data["demands"]
            self.table.setRowCount(len(people))
            for i, employee in enumerate(people):
                self.table.setItem(i, 0, QTableWidgetItem(employee["name"]))
                for day, index in enumerate(r["cells"][7*i:7*i+7]):
                    text = "Nghỉ"
                    if 0 <= index < len(jobs):
                        job = jobs[index]
                        text = f'{job["shift"]} - {job["role"]}'
                    self.table.setItem(i, day + 1, QTableWidgetItem(text))
            self.apply_button.setEnabled(bool(r.get("valid")) and not self.state.running)

        def _apply(self):
            name = self.result_selector.currentText()
            with self.state.lock:
                result = deepcopy(self.state.results.get(name))
                data = deepcopy(self.state.data)
                source = self.state.name
            if not result or not result.get("valid") or not data:
                QMessageBox.warning(self, "Chưa thể áp dụng", "Chỉ có thể áp dụng lịch hợp lệ.")
                return
            self.result_ready.emit({"data": data, "results": {name: result}, "source": source})

        def stop_server(self):
            # Kept for compatibility with main.py created in the previous revision.
            self.state.stop.set()
            if hasattr(self, "timer"):
                self.timer.stop()


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--screen":
        from main import QApplication, MainWindow, QFont
        app = QApplication([])
        app.setFont(QFont("Segoe UI", 10))
        window = MainWindow()
        add_algorithm_button(window, window.close)
        window.stack.setCurrentIndex(PAGES[sys.argv[2]][0])
        window.show()
        sys.exit(app.exec())
    port = os.environ.get("ROSTER_PORT", "5187")
    if not port.isdecimal() or not 1 <= int(port) <= 65535:
        sys.exit("ROSTER_PORT must be between 1 and 65535.")
    # Binding to port zero lets the OS reserve a free port atomically.
    ports = (int(port),) if "ROSTER_PORT" in os.environ else (*range(5187, 5197), 0)
    for candidate in ports:
        try:
            server = LocalServer(("127.0.0.1", candidate), Web)
            break
        except OSError as error:
            if candidate == ports[-1]:
                sys.exit(f"Cannot start server. Check ROSTER_PORT. ({error})")
    with server:
        url = f"http://127.0.0.1:{server.server_port}"
        print(url, flush=True)
        if "--desktop" in sys.argv:
            if not DESKTOP or find_spec("PyQt6.QtWebEngineWidgets") is None:
                sys.exit("Install desktop dependencies: python -m pip install -r requirements-desktop.txt")
            from gui.algorithm_desktop import run
            sys.exit(run(server, url))
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
