"""Read and write café shift schedules without replacing a good file on failure."""
from copy import deepcopy
from datetime import datetime, timedelta
from io import BytesIO
import json
import re
from xml.etree import ElementTree as ET
from zipfile import BadZipFile, ZipFile, ZIP_DEFLATED, ZIP_STORED
import zlib
from pathlib import Path
import sys
from tempfile import NamedTemporaryFile

if __package__:
    from .validate_data import MAX_BYTES, check, validate_data
else:
    from validate_data import MAX_BYTES, check, validate_data


HEADERS = {
    "Tuần làm việc": ["Chi nhánh", "Ngày bắt đầu", "Nghỉ giữa hai ca (giờ)"],
    "Nhân viên": ["Mã nhân viên", "Họ tên", "Vị trí có thể làm", "Giờ mục tiêu", "Ca tối mục tiêu", "Kết thúc ca trước"],
    "Ca làm việc": ["Tên ca", "Giờ bắt đầu", "Thời lượng (giờ)", "Ca tối"],
    "Nhu cầu": ["Tên ca", "Vị trí"] + [f"Ngày {i}" for i in range(1, 8)],
    "Đăng ký": ["Mã nhân viên", "Ngày trong kỳ", "Loại đăng ký", "Tên ca"],
}


def _xml(book, path):
    raw = book.read(path)
    if b"\x00" in raw or b"<!DOCTYPE" in raw.upper() or b"<!ENTITY" in raw.upper():
        raise ValueError("Tệp có nội dung XML không được hỗ trợ.")
    return ET.fromstring(raw)


def _sheet(book, path, name, strings):
    """Read only the template data. No extraction, macros, external links or formula execution."""
    headers = HEADERS[name]
    columns = "BCDEFGHIJ"[:len(headers)]
    rows = []
    found = False
    for row in _xml(book, path).findall("{*}sheetData/{*}row"):
        n = int(row.attrib["r"])
        if n < 6:
            continue
        cells = {}
        for c in row.findall("{*}c"):
            address = c.attrib["r"]
            col = address.rstrip("0123456789")
            if n == 6 and col == "A":
                continue
            kind = c.get("t", "n")
            if c.find("{*}f") is not None or kind in ("e", "b"):
                raise ValueError(f"{name}, ô {address} cần giá trị trực tiếp, không dùng công thức hoặc ô lỗi.")
            value = c.findtext("{*}v", "")
            if kind == "s":
                idx = int(value)
                if not 0 <= idx < len(strings):
                    raise ValueError(f"{name}, ô {address} không đọc được.")
                value = strings[idx]
            elif kind == "inlineStr":
                value = "".join(t.text or "" for t in c.iterfind(".//{*}t"))
            if not value.strip():
                continue
            if len(col) != 1 or col not in columns or col in cells:
                raise ValueError(f"{name}, ô {address} nằm ngoài mẫu hoặc bị trùng.")
            cells[col] = value.strip()
        values = [cells.get(letter, "") for letter in columns]
        if n == 6:
            if values != headers:
                raise ValueError(f"{name}, dòng 6 sai tiêu đề. Giữ nguyên các cột trong tệp mẫu.")
            found = True
        elif cells:
            rows.append((n, values))
    if not found:
        raise ValueError(f"Thiếu hàng tiêu đề ở trang {name}.")
    return rows


def _integer(value, where):
    if not re.fullmatch(r"[0-9]{1,5}(?:\.0+)?", value):
        raise ValueError(f"{where} cần số nguyên không âm.")
    return int(value.split(".")[0])


def _datetime(value, where, epoch):
    try:
        if re.fullmatch(r"\d+(?:\.\d+)?", value):
            return epoch + timedelta(seconds=round(float(value) * 86400))
        if "/" in value:
            fmt = "%d/%m/%Y %H:%M" if " " in value else "%d/%m/%Y"
            return datetime.strptime(value, fmt)
        result = datetime.fromisoformat(value.removesuffix("Z"))
        if result.tzinfo is None:
            return result
    except (ValueError, OverflowError):
        pass
    raise ValueError(f"{where} có ngày hoặc giờ không hợp lệ.")


def _workbook(document, names):
    try:
        with ZipFile(BytesIO(document)) as book:
            entries = book.infolist()
            if (len(entries) > 200 or len(set(book.namelist())) != len(entries)
                    or sum(entry.file_size for entry in entries) > 12 * MAX_BYTES
                    or any(e.compress_type not in (ZIP_STORED, ZIP_DEFLATED) for e in entries)):
                raise ValueError("Tệp Excel quá lớn hoặc có cấu trúc không hỗ trợ.")
            main = _xml(book, "xl/workbook.xml")
            props = main.find("{*}workbookPr")
            epoch = datetime(1904, 1, 1) if props is not None and props.get("date1904") in ("1", "true") else datetime(1899, 12, 30)
            rels = {r.attrib["Id"]: r.attrib["Target"] for r in _xml(book, "xl/_rels/workbook.xml.rels")
                    if r.get("TargetMode") != "External" and r.get("Type", "").endswith("/worksheet")}
            strings = []
            if "xl/sharedStrings.xml" in book.namelist():
                for item in _xml(book, "xl/sharedStrings.xml").findall("{*}si"):
                    strings.append("".join(t.text or "" for t in item.iterfind(".//{*}t")))
            sheets = {}
            for sheet in main.findall("{*}sheets/{*}sheet"):
                name = sheet.attrib["name"]
                if name not in names:
                    continue
                rid = sheet.attrib["{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"]
                path = rels[rid]
                path = path[1:] if path.startswith("/") else "xl/" + path
                if not path.startswith("xl/worksheets/") or ".." in path or name in sheets:
                    raise ValueError("Liên kết trang tính không hợp lệ.")
                sheets[name] = _sheet(book, path, name, strings)
            missing = sorted(names - sheets.keys())
            if missing:
                raise ValueError("Thiếu trang tính " + ", ".join(missing) + ".")
            return sheets, epoch
    except (BadZipFile, ET.ParseError, KeyError, RuntimeError, OSError, EOFError,
            zlib.error, LookupError, OverflowError) as exc:
        raise ValueError("Không đọc được Excel. Hãy mở tệp mẫu và lưu lại dạng .xlsx.") from exc


def read_excel(document, *, section="all", current=None, excluded_shifts=()):
    groups = {"staff": {"Nhân viên", "Đăng ký"}, "shifts": {"Ca làm việc", "Nhu cầu"}}
    if section != "all" and (section not in groups or current is None):
        raise ValueError("Hãy chọn phần dữ liệu cần nhập.")
    sheets, epoch = _workbook(document, groups.get(section, set(HEADERS)) | {"Tuần làm việc"})
    if len(sheets["Tuần làm việc"]) != 1:
        raise ValueError("Trang Tuần làm việc cần đúng một dòng dữ liệu.")
    n, (dept, raw_date, rest) = sheets["Tuần làm việc"][0]
    start = _datetime(raw_date, f"Tuần làm việc, C{n}", epoch)
    if start.time() != datetime.min.time():
        raise ValueError("Ngày bắt đầu không được bao gồm giờ.")
    data = {"startDate": start.date().isoformat(), "minRestHours": _integer(rest, f"Tuần làm việc, D{n}")}
    if dept:
        data["department"] = dept
    if section != "all":
        if any(data.get(k) != current.get(k) for k in ("startDate", "department", "minRestHours")):
            raise ValueError("Chi nhánh, ngày bắt đầu hoặc thời gian nghỉ khác kỳ hiện tại. Kiểm tra lại trang Tuần làm việc.")
        data = deepcopy(current)
    if "Nhân viên" in sheets:
        employees = {}
        for n, (code, name, skills, hours, nights, previous) in sheets["Nhân viên"]:
            if not code or code in employees:
                raise ValueError(f"Nhân viên, B{n} thiếu mã hoặc trùng mã.")
            employee = dict(id=code, name=name, skills=[s.strip() for s in skills.split(",")],
                            targetHours=_integer(hours, f"Nhân viên, E{n}"),
                            targetNights=_integer(nights, f"Nhân viên, F{n}"), unavailable=[], wishes=[])
            if previous:
                employee["previousEnd"] = _datetime(previous, f"Nhân viên, G{n}", epoch).isoformat()
            employees[code] = employee
        for n, (code, day, kind, shift) in sheets["Đăng ký"]:
            if code not in employees:
                raise ValueError(f"Đăng ký, B{n} không khớp mã trên trang Nhân viên.")
            key = {"Báo vắng": "unavailable", "Nguyện vọng": "wishes"}.get(kind)
            if not key:
                raise ValueError(f"Đăng ký, D{n} cần chọn Báo vắng hoặc Nguyện vọng.")
            item = {"day": _integer(day, f"Đăng ký, C{n}")}
            if section == "staff" and shift.casefold() in excluded_shifts:
                continue
            if shift:
                item["shift"] = shift
            employees[code][key].append(item)
        data["employees"] = list(employees.values())
    if "Ca làm việc" in sheets:
        data["shifts"] = []
        for n, (name, start, hours, night) in sheets["Ca làm việc"]:
            if night not in ("Có", "Không"):
                raise ValueError(f"Ca làm việc, E{n} cần chọn Có hoặc Không.")
            data["shifts"].append(dict(name=name, startHour=_integer(start, f"Ca làm việc, C{n}"),
                                       hours=_integer(hours, f"Ca làm việc, D{n}"), night=night == "Có"))
        data["demands"] = [dict(shift=s, role=r, counts=[_integer(v, f"Nhu cầu, {col}{n}")
                              for col, v in zip("DEFGHIJ", counts)])
                           for n, (s, r, *counts) in sheets["Nhu cầu"]]
    encode_data(data)  # Accept only workbooks that can be saved and reloaded as JSON.
    return data


def parse_data(document, *, section="all", current=None, excluded_shifts=()):
    if len(document) > MAX_BYTES:
        raise ValueError("Tệp vượt quá 1 MB.")
    if document.startswith(b"PK"):
        return read_excel(document, section=section, current=current, excluded_shifts=excluded_shifts)
    if section != "all":
        raise ValueError("Nhập riêng từng phần cần dùng tệp Excel mẫu.")
    return validate_data(document)


def read_data(path, *, section="all", current=None):
    with open(path, "rb") as source:
        return parse_data(source.read(MAX_BYTES + 1), section=section, current=current)


def encode_data(data):
    check(data)
    raw = json.dumps(data, ensure_ascii=False, indent=2).encode()
    if len(raw) > MAX_BYTES:
        raw = json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode()
    if len(raw) > MAX_BYTES:
        raise ValueError("Tệp vượt quá 1 MB.")
    return raw


def write_data(path, data):
    target = Path(path)
    if target.suffix.lower() != ".json":
        raise ValueError("Chọn tệp đích có đuôi .json.")
    document = encode_data(data)
    output = NamedTemporaryFile(dir=target.parent, delete=False)
    temp = Path(output.name)
    try:
        with output:
            output.write(document)
        temp.replace(target)
    finally:
        temp.unlink(missing_ok=True)


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("python core/data_manager.py datasets/medium.json ban-sao.json")
    try:
        write_data(sys.argv[2], read_data(sys.argv[1]))
    except (ValueError, OSError) as error:
        sys.exit(str(error))
