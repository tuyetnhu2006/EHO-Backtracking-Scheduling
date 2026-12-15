"""Local, server-rendered shift planner. Run with python gui/algorithm_view.py."""
from copy import deepcopy
from datetime import date, timedelta
from email.parser import BytesParser
from email.policy import default
from html import escape
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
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

from algorithms import eho
from core.data_manager import encode_data, parse_data
from core.validate_data import MAX_BYTES, check


TEMPLATE = ROOT / "Mau_phan_ca.xlsx"
EXCEL = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
MODES = {"Nhanh": 30, "Tiêu chuẩn": 100, "Kỹ": 200}


FONTS = {"/fonts/" + p.name: p for p in (ROOT / "wwwroot/fonts").glob("*.woff2")}
ICONS = {p.stem: p.read_text(encoding="utf-8").replace("<svg", '<svg aria-hidden="true"')
         for p in (ROOT / "wwwroot/icons").glob("*.svg")}


class Session:
    def __init__(self, *, evaluate=None, check_constraints=None):
        self.evaluate = evaluate
        self.check_constraints = check_constraints
        self.last = monotonic()
        self.lock = Lock()
        self.clear()

    def clear(self):
        self.mode = 'Tiêu chuẩn'
        self.data = None
        self.plan = None
        self.progress = 0
        self.running = False
        self.stop = Event()
        self.notice = ""
        self.version = secrets.token_hex(12)

    def replace(self, data):
        check(data)
        self.plan = None
        self.data = data
        self.version = secrets.token_hex(12)

    def schedule(self, mode):
        self.mode = mode
        self.running = True
        self.stop.clear()
        self.notice = ""
        self.plan = None
        self.progress = 0
        self.version = secrets.token_hex(12)
        Thread(target=self._work, daemon=True).start()

    def _work(self):
        try:
            result = eho.run(self.data, self.report, self.stop.is_set, rounds=MODES[self.mode],
                             evaluate=self.evaluate, check_constraints=self.check_constraints)
            notice = ""
            if result.stopped:
                notice = "Xếp ca đã dừng"
            elif result.best.shortages:
                notice = "Chưa xếp đủ người. Hãy kiểm tra nhu cầu nhân sự và dữ liệu nhân viên."
            elif result.best.valid is False:
                notice = "Chưa tìm được phương án đáp ứng quy định làm việc."
        except Exception:
            traceback.print_exc()
            result = None
            notice = "Chưa tạo được lịch. Vui lòng kiểm tra lại dữ liệu."
        with self.lock:
            self.plan = result
            self.notice = notice
            self.running = False

    def report(self, percent):
        self.progress = percent
        # Pace quick runs in the UI only. A stop request wakes the worker immediately.
        if percent < 100:
            self.stop.wait(1.5 / MODES[self.mode])


def shift_time(s):
    return f'{s["startHour"]:02}:00–{(s["startHour"] + s["hours"]) % 24:02}:00'


def weekday(d):
    return "CN" if d.weekday() == 6 else f"Thứ {d.weekday()+2}"


def planner(state, days, edit, values, invalid):
    data = state.data
    jobs = data["demands"]
    tabs, headers, totals = [], [], []
    for i, d in enumerate(days):
        label = f'{weekday(d)}<span>{d:%d/%m}</span>'
        checked = "checked" if i == (invalid[1] if invalid else 0) else ""
        tabs.append(f'<label><input type="radio" name="day" value="{i}" {checked}>{label}</label>')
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
    edit_link = f'<a class="edit" href="/edit">{ICONS["pencil"]}Chỉnh sửa</a>'
    return f'''<form method="post" action="/save" novalidate>
      <input type="hidden" name="version" value="{state.version}">
      <div class="toolbar"><h2>Nhu cầu nhân sự theo ca</h2>
        {'<a href="/">Hủy</a><button class="primary">Lưu thay đổi</button>' if edit else edit_link}
      </div>
      <div class="days" role="group" aria-label="Chọn ngày">{"".join(tabs)}</div>
      <div class="scroll"><table class="needs" aria-label="Nhu cầu nhân sự theo ca">
        <thead><tr><th>Ca làm</th><th>Vị trí</th>{"".join(headers)}</tr></thead>
        {"".join(rows)}{footer}</table></div>
      </form>'''


def page(state, path="/", error="", values=None, invalid=None):
    data = state.data
    days = [date.fromisoformat(data["startDate"]) + timedelta(days=i) for i in range(7)] if data else []
    edit = path == "/edit" and bool(data)
    disabled = "" if data else "disabled"
    version = f'<input type="hidden" name="version" value="{state.version}">'
    controls = files = ""
    if state.running:
        title = "Đang dừng xếp ca" if state.stop.is_set() else "Đang xếp ca"
        body = f'''<section class="progress">
          <form action="/stop" method="post">{version}<button>Dừng xếp ca</button></form>
          <div class="track" aria-hidden="true"><div class="fill"></div></div>
          <div class="updates"><!--progress--></div></section>'''
    else:
        title = "Chỉnh sửa số người mỗi ca" if edit else "Phân ca nhân viên"
        body = planner(state, days, edit, values or {}, invalid) if data else '''
            <div class="toolbar"><h2>Nhu cầu nhân sự theo ca</h2></div>
            <div class="scroll"><table class="needs" aria-label="Nhu cầu nhân sự theo ca">
              <thead><tr><th>Ca làm</th><th>Vị trí</th><th>Ngày 1</th><th>Ngày 2</th><th>Ngày 3</th>
              <th>Ngày 4</th><th>Ngày 5</th><th>Ngày 6</th><th>Ngày 7</th></tr></thead>
              <tbody></tbody></table>
              <div class="empty">
                <svg viewBox="0 0 160 112" aria-hidden="true">
                  <ellipse cx="80" cy="97" rx="66" ry="6" fill="#f3ede4"/>
                  <g stroke="#795548" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                    <rect x="31" y="21" width="88" height="73" rx="8" fill="white"/>
                    <path d="M31 42V29q0-8 8-8h72q8 0 8 8v13Z" fill="#e2c6a8"/>
                    <path d="M49 14v14m26-14v14m26-14v14"/>
                    <path d="M46 56h58M46 68h42M46 80h32" stroke="#dccfc0" stroke-dasharray="6 11" stroke-width="5"/>
                    <path d="M128 67h6a9 9 0 0 1 0 18h-8" fill="none"/>
                    <path d="M88 64h42v11q0 19-21 19T88 75Z" fill="#dce9d9"/>
                    <path d="M84 94h52M103 57c5-6-5-7 0-13m10 13c5-6-5-7 0-13" fill="none"/>
                  </g>
                </svg>
                <h3>Chưa có dữ liệu phân ca</h3>
                <p>Nhập tệp Excel hoặc JSON để bắt đầu.</p>
              </div></div>'''
        if not edit:
            options = "".join(f'<option {"selected" if state.mode == m else ""}>{m}</option>' for m in MODES)
            controls = f'''<form class="actions" action="/run" method="post">{version}
                <label>Chế độ <select name="mode" {disabled}>{options}</select></label>
                <button class="primary" {disabled}>Xếp ca</button></form>'''
            file_actions = f'''<div class="file-actions">
              <a href="/download" download>Lưu dữ liệu</a>
              <button type="button" class="clear" popovertarget="clear-data">{ICONS["trash-2"]}Xóa dữ liệu</button>
              <div id="clear-data" popover role="dialog" aria-labelledby="clear-title">
                <h2 id="clear-title">Xóa dữ liệu trong phiên này?</h2>
                <p>Bảng sẽ trở về trạng thái trống. Các thay đổi chưa lưu sẽ mất. Tệp trên máy vẫn được giữ nguyên.</p>
                <form action="/clear" method="post">{version}
                  <button type="button" popovertarget="clear-data" popovertargetaction="hide" autofocus>Hủy</button>
                  <button class="confirm">Xác nhận xóa</button>
                </form>
              </div>
            </div>''' if data else ""
            files = f'''<div class="files">
              <details><summary>Nhập dữ liệu{ICONS["chevron-down"]}</summary>
                <form action="/import" method="post" enctype="multipart/form-data">{version}
                <label>Phần cần nhập<select name="section">
                  <option value="all">Toàn bộ dữ liệu</option>
                  <option value="staff" {disabled}>Nhân viên và đăng ký</option>
                  <option value="shifts" {disabled}>Ca làm việc và nhu cầu</option>
                </select></label>
                <label>Chọn tệp Excel hoặc JSON<input type="file" name="file" accept=".xlsx,.json" required></label>
                <button>Nhập tệp</button></form>
              </details>
              <a href="/template" download>{ICONS["download"]}Tải mẫu Excel</a>
              {file_actions}
            </div>'''
    unit = period = ""
    if data:
        count = sum(sum(j["counts"]) for j in data["demands"])
        unit = escape(data.get("department", ""))
        period = f'''<div class="period"><span>{days[0]:%d/%m/%Y} – {days[-1]:%d/%m/%Y}</span>
      <span>{len(data["employees"])} nhân viên</span><span>{count} lượt làm việc</span><span>Nghỉ giữa ca lúc <time datetime="11:00">11:00</time></span></div>'''
    error = error or (state.notice if not edit else "")
    notice = f'<div id="error" class="alert" role="alert">{escape(error)}</div>' if error else ""
    return f'''<!doctype html><html lang="vi"><head><meta charset="utf-8">
      <meta name="viewport" content="width=device-width, initial-scale=1">
      <link rel="stylesheet" href="/app.css"><link rel="icon" href="data:,"><title>{title}</title></head>
      <body><header><div class="wrap bar"><div class="brand">
      <svg viewBox="0 0 40 40" aria-hidden="true" fill="currentColor">
        <ellipse cx="20" cy="20" rx="14" ry="20" transform="rotate(37 20 20)"/>
        <path d="M30 4C10 11 30 29 10 36" stroke="white" stroke-width="2.6" fill="none"/></svg>
      Coffee</div>
      <div class="unit">{unit}</div></div></header>
      <main class="wrap"><div class="title"><div><h1>{title}</h1>
      {period}</div></div>
      {files}{notice}<section class="sheet">{body}{controls}</section></main></body></html>'''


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
            raw = part.get_payload(decode=True) or b""
            fields[name] = raw if name == "file" else raw.decode("utf-8", errors="replace")
    if not fields.get("file"):
        raise ValueError("Hãy chọn tệp có dữ liệu.")
    return fields


def form_values(raw):
    return {key: values[-1] for key, values in parse_qs(raw, keep_blank_values=True, max_num_fields=300).items()}


class Web(BaseHTTPRequestHandler):
    def reply(self, body, kind="text/html; charset=utf-8", code=200, redirect=None, nonce=None):
        if isinstance(body, str):
            body = body.encode()
        self.send_response(code)
        self.send_header("Content-Type", kind)
        if nonce is None:
            self.send_header("Content-Length", str(len(body)))
        else:
            self.close_connection = True
            self.send_header("Connection", "close")
        self.send_header("Cache-Control", "private, max-age=86400" if kind == "font/woff2" else "no-store")
        style = f" 'nonce-{nonce}'" if nonce else ""
        self.send_header("Content-Security-Policy", f"default-src 'none'; style-src 'self'{style}; img-src data:; font-src 'self'; form-action 'self'; frame-ancestors 'none'")
        if redirect:
            self.send_header("Location", redirect)
        if kind == "application/json":
            self.send_header("Content-Disposition", 'attachment; filename="du-lieu-phan-ca.json"')
        if kind == EXCEL:
            self.send_header("Content-Disposition", 'attachment; filename="Mau_phan_ca.xlsx"')
        if self.new_cookie:
            self.send_header("Set-Cookie", f"roster={self.new_cookie}; Path=/; HttpOnly; SameSite=Strict")
        self.end_headers()
        self.wfile.write(body)

    def stream_progress(self, state, version, html):
        """Send measured progress in a single response without holding the session lock."""
        head, tail = html.split("<!--progress-->", 1)
        nonce = secrets.token_urlsafe(18)
        previous = -1
        try:
            self.reply(head, nonce=nonce)
            while True:
                with state.lock:
                    if state.version != version:
                        break
                    percent, running = state.progress, state.running
                if percent != previous:
                    update = (f'<style nonce="{nonce}">.fill{{width:{percent}%}}</style>'
                              f'<strong role="progressbar" aria-label="Tiến độ xếp ca" '
                              f'aria-valuenow="{percent}">{percent}%</strong>')
                    self.wfile.write(update.encode())
                    self.wfile.flush()
                    previous = percent
                if not running:
                    break
                sleep(0.02)
            if previous == 100:
                sleep(0.2)
            self.wfile.write(('<meta http-equiv="refresh" content="0;url=/">' + tail).encode())
        except ConnectionError:
            return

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
        if path in FONTS:
            return self.reply(FONTS[path].read_bytes(), "font/woff2")
        if path == "/app.css":
            return self.reply((ROOT / "wwwroot/app.css").read_bytes(), "text/css; charset=utf-8")
        if path == "/template" and self.command == "GET":
            return self.reply(TEMPLATE.read_bytes(), EXCEL)
        state = self.session()
        if self.command == "GET" and path in ("/", "/edit"):
            with state.lock:
                html = page(state, path)
                version = state.version
                running = state.running
            if running:
                return self.stream_progress(state, version, html)
            return self.reply(html)
        with state.lock:
            if self.command == "GET":
                if path == "/download" and state.data is None:
                    return self.reply("", code=303, redirect="/")
                if path == "/download":
                    return self.reply(encode_data(state.data), "application/json")
                return self.send_error(404)
            if path not in ("/run", "/stop", "/save", "/import", "/clear"):
                return self.send_error(404)
            if not self.headers.get("Content-Length", "").isdigit():
                return self.send_error(411)
            length = int(self.headers["Content-Length"])
            if length > MAX_BYTES + 4096:
                return self.reply(page(state, error="Vui lòng chọn tệp tối đa 1 MB."), code=413)
            body = self.rfile.read(length)
            try:
                fields = (upload(self.headers.get("Content-Type", ""), body) if path == "/import"
                          else form_values(body.decode("utf-8", errors="replace")))
                if fields.get("version") != state.version:
                    return self.reply(page(state, error="Dữ liệu đã thay đổi. Kiểm tra lại tuần làm việc."), code=409)
                if state.data is None and (path != "/import" or fields.get("section") != "all"):
                    raise ValueError("Vui lòng nhập toàn bộ dữ liệu trước.")
                if path == "/stop":
                    state.stop.set()
                elif not state.running:
                    if path == "/import":
                        section = fields.get("section")
                        data = parse_data(fields["file"], section=section, current=state.data)
                        state.replace(data)
                        state.notice = ""
                    elif path == "/clear":
                        state.clear()
                    elif path == "/run":
                        mode = fields.get("mode")
                        if mode not in MODES:
                            raise ValueError("Hãy chọn chế độ xếp ca.")
                        state.schedule(mode)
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
                            state.replace(updated)
                        except ValueError as exc:
                            return self.reply(page(state, "/edit", str(exc), fields), code=400)
                        state.notice = ""
            except ValueError as exc:
                return self.reply(page(state, error=f"{exc} Dữ liệu cũ được giữ nguyên." if state.data else str(exc)), code=400)
            self.reply("", code=303, redirect="/")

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
