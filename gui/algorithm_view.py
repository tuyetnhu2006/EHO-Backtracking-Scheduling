"""Local, server-rendered shift planner. Run with python gui/algorithm_view.py."""
from copy import deepcopy
from datetime import date, timedelta
from email.parser import BytesParser
from email.policy import default
from html import escape
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import json
from multiprocessing import get_context
import os
import secrets
import sys
from threading import Event, Thread, Lock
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
           if p.stem in ("small", "medium", "large")}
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
        options["stop_on_first"] = fields.get("first", "yes") == "yes"
    elif options["population"] < 2 * options["clans"]:
        raise ValueError("Mỗi đàn cần ít nhất 2 cá thể. Hãy tăng quần thể hoặc giảm số đàn.")
    return options


def search(data, options, pipe):
    # Backtracking has no cancellation callback. Isolate it so Stop affects only this run.
    with pipe:
        try:
            result = backtracking.run(data, **options)
            pipe.send(dict(cells=result["cells"], valid=result["is_valid"],
                           fitness=result["fitness"], seconds=result["runtime"],
                           limit=result["stopped"], **result["statistics"]))
        except RecursionError:
            pipe.send("Lịch quá lớn cho Backtracking. Hãy giảm nhu cầu hoặc dùng EHO.")
        except ValueError as exc:
            pipe.send(str(exc))


def run_search(data, options, stop):
    ctx = get_context("spawn")
    reader, writer = ctx.Pipe(duplex=False)
    with reader, writer:
        process = ctx.Process(target=search, args=(data, options, writer), daemon=True)
        process.start()
        writer.close()
        try:
            while not reader.poll(0.05):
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


class Session:
    def __init__(self):
        self.last = monotonic()
        self.lock = Lock()
        self.stop = Event()
        self.running = False
        self.clear()

    def clear(self):
        self.selected = BT
        self.options = {a: settings({}, a) for a in (BT, EHO)}
        self.replace(None, "")

    def replace(self, data, name):
        if data is not None:
            check(data)
        self.data, self.name = data, name
        self.results = {}
        self.notice = ""
        self.version = secrets.token_hex(12)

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
        self.selected = algo
        self.options.update(options)
        self.results = {}
        self.notice = ""
        self.running = True
        self.stop.clear()
        self.current, self.progress, self.started = queue[0], 0, monotonic()
        self.version = secrets.token_hex(12)
        Thread(target=self._work, args=(options,), daemon=True).start()

    def report(self, value):
        with self.lock:
            self.progress = value

    def _work(self, options):
        notice = ""
        try:
            for algo, args in options.items():
                with self.lock:
                    self.current, self.progress, self.started = algo, 0, monotonic()
                if self.stop.is_set():
                    break
                if algo == BT:
                    result = run_search(self.data, args, self.stop)
                else:
                    run = eho.run(self.data, self.report, self.stop.is_set,
                                  evaluate=evaluate, check_constraints=check_constraints, **args)
                    result = dict(cells=run.best.cells, valid=run.best.valid, fitness=run.best.fitness,
                                  seconds=monotonic()-self.started, evaluations=run.evaluations,
                                  rounds=len(run.history)-1)
                with self.lock:
                    if self.stop.is_set():
                        break
                    self.results[algo] = dict(result, parameters=args)
        except ValueError as exc:
            notice = str(exc)
        except Exception:
            traceback.print_exc()
            notice = "Không thể hoàn tất lần chạy. Hãy kiểm tra dữ liệu và tham số."
        finally:
            with self.lock:
                self.notice = "Xếp ca đã dừng" if self.stop.is_set() else notice
                self.running = False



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


def files(state, version):
    data = state.data
    disabled = "" if data else "disabled"
    details = "Chọn dữ liệu mẫu hoặc nhập tệp Excel, JSON"
    if data:
        count = sum(sum(job["counts"]) for job in data["demands"])
        details = f'{len(data["employees"])} nhân viên · 7 ngày · {count} lượt làm việc'
    choices = "".join(
        f'<option {"selected" if n == state.name else ""}>{n}</option>'
        for n in ("medium.json", "small.json", "large.json") if n in SAMPLES
    )
    actions = f'''<a class="btn" href="/preview">Xem trước dữ liệu</a>
        <button type="button" class="link" popovertarget="reset">Xóa dữ liệu</button>
        <form id="reset" popover method="post" action="/clear">{version}
          <h3>Xóa dữ liệu trong phiên này?</h3><p>Tệp trên máy vẫn được giữ nguyên.</p>
          <button type="button" popovertarget="reset">Hủy</button> <button class="danger">Xác nhận xóa</button>
        </form>''' if data else ""
    return f'''<section id="input"><h2><i>1</i>Dữ liệu đầu vào</h2>
      <div class="bar"><div class="source">{icon("data")}<div><b>{escape(state.name or "Chưa chọn dữ liệu")}</b>
      <small>{details}</small></div></div>
      <form method="post" action="/sample">{version}<select name="sample" aria-label="Dữ liệu mẫu">{choices}</select>
      <button>Dùng mẫu</button></form>
      <button popovertarget="upload">{'Đổi tệp' if data else 'Nhập tệp'}</button>
      {actions}</div>
      <form id="upload" popover action="/import" method="post" enctype="multipart/form-data">{version}
      <h3>Nhập dữ liệu</h3><label>Phần cần nhập<select name="section">
      <option value="all">Toàn bộ dữ liệu</option><option value="staff" {disabled}>Nhân viên và đăng ký</option>
      <option value="shifts" {disabled}>Ca làm việc và nhu cầu</option></select></label>
      <label>Tệp Excel hoặc JSON (tối đa 1 MB)<input type="file" name="file" accept=".xlsx,.json" required></label>
      <div class="bar"><a href="/template">Tải mẫu Excel</a><button type="button" popovertarget="upload">Hủy</button>
      <button class="primary">Nhập dữ liệu</button></div></form></section>'''


PATHS = {
    "cup": "M3 8h14v6a6 6 0 0 1-6 6H9a6 6 0 0 1-6-6ZM17 9h2a3 3 0 0 1 0 6h-2M7 2v2m4-2v2m4-2v2",
    "data": "M3 6a9 3.5 0 1 0 18 0 9 3.5 0 1 0-18 0v12a9 3.5 0 0 0 18 0V6M3 12a9 3.5 0 0 0 18 0",
    "settings": "M3 6h6m4 0h8M3 18h10m4 0h4M3 12h2m4 0h12M9 4h4v4H9zM5 10h4v4H5zM13 16h4v4h-4z",
    "run": "M6 3l14 9-14 9Z",
    "results": "M3 3v18h18M8 16v-5m5 5V5m5 11V8",
    BT: "M10 2h4v4h-4zM12 6v4m-8 5v-5h16v5M12 10v5M2 16h4v4H2zM10 16h4v4h-4zM18 16h4v4h-4z",
    EHO: "M2 15V9Q2 4 8 5h5Q19 2 21 9v7q0 4-3 3l-1-2m-1-5v7h-3l-1-5H8l-1 5H4V9m10-4q-6 0-3 6t6-2M19 10v.3",
}


def icon(key):
    return f'<svg aria-hidden="true" viewBox="0 0 24 24"><path d="{PATHS[key]}"/></svg>'


def controls(state, version, values):
    def field(name):
        label, default, low, high = PARAMS[name]
        algo = BT if name == "max_states" else EHO
        value = escape(str(values.get(name, state.options[algo][name])))
        step = "any" if type(default) is float else 1
        return f"""<label>{label}<input name="{name}" type="number" min="{low}" max="{high}"
            step="{step}" value="{value}" placeholder="{low}-{high}" required></label>"""

    cards = ""
    for key, description in ((BT, "Tìm kiếm có quay lui"), (EHO, "Tối ưu hóa bầy voi")):
        checked = "checked" if key == state.selected else ""
        cards += f'''<label class="choice" title="{'Elephant Herding Optimization' if key == EHO else description}"><input type="radio" name="algorithm" value="{key}" {checked}>
        {icon(key)}<b>{key}</b><span>{description}</span></label>'''
    no = "selected" if values.get("first", "yes" if state.options[BT]["stop_on_first"] else "no") == "no" else ""
    disabled = "disabled" if not state.data else ""
    return f'''<form id="config" method="post" action="/run" novalidate>{version}
      <section><h2><i>2</i>Chọn thuật toán</h2><div class="cards">{cards}</div></section>
      <section><h2><i>3</i>Tham số thuật toán</h2>
      <div class="bt">{field("max_states")}
      <label>Dừng ở lịch hợp lệ đầu tiên<select name="first"><option value="yes">Có</option>
      <option value="no" {no}>Không</option></select></label></div>
      <div class="eho">{"".join(field(k) for k in list(PARAMS)[1:])}</div>
      <details><summary>Tham số khi so sánh</summary>
      <p>Chọn từng thuật toán để chỉnh tham số trước khi so sánh trên cùng bộ dữ liệu.</p></details></section>
      <section id="run"><h2><i>4</i>Thực thi</h2><div class="bar">
      <button class="primary" {disabled}>{icon("run")}Chạy thuật toán</button>
      <button name="compare" {disabled}>{icon("results")}So sánh Backtracking và EHO</button>
      </div></section></form>'''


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


def results(state, version):
    if state.running:
        return f'''<div class="bar"><b>Đang chạy thuật toán</b>
        <form method="post" action="/stop">{version}<button class="danger">Dừng xếp ca</button></form></div>
        <div class="live" aria-live="polite"><!--progress--></div>'''
    if not state.results:
        return '<p class="empty">Chưa có kết quả</p>' if not state.notice else ""
    rows = schedules = ""
    for name, r in state.results.items():
        ok = r["valid"]
        status = "Hợp lệ" if ok else "Chưa hợp lệ"
        detail = (f'{r["states"]:,} trạng thái · {r["backtracks"]:,} lần quay lui' if name == BT
                  else f'{r["rounds"]} vòng · {r["evaluations"]:,} lần đánh giá')
        if r.get("limit"):
            detail += " · Đạt giới hạn"
        rows += f'''<tr><th>{name}</th><td>{r["seconds"]:.4f} s</td><td>{r["fitness"]:g}</td>
        <td class="{'ok' if ok else 'error'}">{status}</td><td>{detail}</td>
        <td><a href="/result/{name}">Xuất JSON</a></td></tr>'''
        people = roster(state.data, r)
        heads = "".join(f"<th>{day[8:]}/{day[5:7]}</th>" for day in people[0]["days"])
        body = "".join('<tr><th>'+escape(p["name"])+'</th>'+''.join(
            f'<td>{escape(v)}</td>' for v in p["days"].values())+'</tr>' for p in people)
        schedules += f"""<details><summary>Xem lịch {name}</summary><div class="scroll">
        <table><thead><tr><th>Nhân viên</th>{heads}</tr></thead><tbody>{body}</tbody></table></div></details>"""
    return f'''<div class="scroll"><table><thead><tr><th>Thuật toán</th><th>Thời gian</th>
      <th>Fitness ↓</th><th>Lịch</th><th>Thống kê</th><th>Kết quả</th></tr></thead>
      <tbody>{rows}</tbody></table></div>{schedules}'''


def page(state, path="/", error="", values=None, invalid=None):
    data = state.data
    version = f'<input type="hidden" name="version" value="{state.version}">'
    message = error or state.notice
    alert = f'<p class="error" id="error" role="alert">{escape(message)}</p>' if message else ""
    if path in ("/preview", "/edit") and data and not state.running:
        days = [date.fromisoformat(data["startDate"]) + timedelta(days=i) for i in range(7)]
        content = f'''<section><div class="bar"><a href="/">← Quay lại</a><b>{escape(state.name)}</b>
        <a href="/download">Lưu dữ liệu JSON</a></div>{alert}
        {planner(state, days, path == "/edit", values or {}, invalid)}</section>'''
    else:
        setup = "" if state.running else files(state, version) + controls(state, version, values or {})
        content = f'''{alert}{setup}<section id="results"><h2><i>5</i>Kết quả thực thi</h2>
                    {results(state, version)}</section>'''
    base = "/" if path != "/" else ""
    nav = "".join(f'<a href="{base}#{anchor}">{icon(key)}{title}</a>' for anchor, key, title in (
        ("input", "data", "Dữ liệu đầu vào"), ("config", "settings", "Thiết lập thuật toán"),
        ("run", "run", "Thực thi"), ("results", "results", "Kết quả")))
    return f'''<!doctype html><html lang="vi"><head><meta charset="utf-8">
      <meta name="viewport" content="width=device-width, initial-scale=1">
      <link rel="stylesheet" href="/app.css"><link rel="icon" href="data:,">
      <title>Thiết lập và thực thi thuật toán</title></head>
      <body><aside><div class="brand">{icon("cup")}<span>Hệ thống xếp lịch <br>quán cà phê</span></div>
      <nav>{nav if not state.running else ""}</nav></aside><main>
      <h1>Thiết lập và thực thi thuật toán</h1>{content}</main></body></html>'''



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
                         "img-src data:; form-action 'self'; frame-ancestors 'none'")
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
                    percent, algo = state.progress, state.current
                    elapsed = monotonic() - state.started
                value = f'value="{percent}"' if algo == EHO else ""
                label = f"{percent}%" if algo == EHO else "Đang tìm lịch"
                update = (f'<div><progress aria-label="Tiến độ" max="100" {value}></progress>'
                          f'{algo} · {label} · {elapsed:.1f} s</div>')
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
                sessions[token] = Session()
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
            if path not in ("/run", "/stop", "/save", "/import", "/clear", "/sample"):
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
                if state.data is None and path != "/sample" and (path != "/import" or fields.get("section") != "all"):
                    raise ValueError("Vui lòng nhập toàn bộ dữ liệu trước.")
                if path == "/stop":
                    state.stop.set()
                elif not state.running:
                    if path == "/sample":
                        sample = SAMPLES.get(fields.get("sample"))
                        if not sample or not sample.exists():
                            raise ValueError("Không tìm thấy tệp mẫu.")
                        state.replace(parse_data(sample.read_bytes()), sample.name)
                    elif path == "/import":
                        section = fields.get("section")
                        data = parse_data(fields["file"], section=section, current=state.data)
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


if __name__ == "__main__":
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
        print(f"http://127.0.0.1:{server.server_port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
