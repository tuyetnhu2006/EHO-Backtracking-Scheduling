"""Check the seven-day roster before accepting an upload or running EHO."""
from datetime import date, datetime
import json
import sys

MAX_BYTES = 1024 * 1024


def require(condition, message):
    if not condition:
        raise ValueError(message)


def fields(item, required, optional=""):
    keys = set(required.split())
    require(isinstance(item, dict) and keys <= item.keys() <= keys.union(optional.split()),
            "Thiếu hoặc thừa thông tin. Hãy kiểm tra lại theo tệp mẫu.")


def number(value, low, high):
    return type(value) is int and low <= value <= high


def label(value):
    return isinstance(value, str) and 0 < len(value) <= 60 and value.strip() == value and value.isprintable()


def check(data):
    fields(data, "startDate minRestHours shifts demands employees", "department")
    if "department" in data:
        require(label(data["department"]), "Tên chi nhánh không hợp lệ.")
    try:
        start = date.fromisoformat(data["startDate"])
        require(1900 <= start.year <= 9998 and start.isoformat() == data["startDate"], "")
    except (ValueError, TypeError):
        raise ValueError("Ngày bắt đầu tuần không hợp lệ.") from None
    require(number(data["minRestHours"], 0, 48), "Thời gian nghỉ phải từ 0 đến 48 giờ.")
    for key, limit, name in (("shifts", 6, "loại ca"), ("employees", 200, "nhân viên"),
                             ("demands", 40, "cặp ca và vị trí")):
        require(isinstance(data[key], list) and 1 <= len(data[key]) <= limit,
                f"Cần từ 1 đến {limit} {name}.")
    shifts = set()
    for s in data["shifts"]:
        fields(s, "name startHour hours night")
        require(label(s["name"]) and s["name"] not in shifts, "Tên ca trống hoặc trùng.")
        shifts.add(s["name"])
        require(number(s["startHour"], 0, 23) and number(s["hours"], 1, 24)
                and type(s["night"]) is bool, f"Kiểm tra lại giờ ca {s['name']}.")
    pairs = set()
    for job in data["demands"]:
        fields(job, "shift role counts")
        pair = job["shift"], job["role"]
        require(all(map(label, pair)) and pair[0] in shifts and pair not in pairs,
                "Ca và vị trí không hợp lệ hoặc bị trùng.")
        pairs.add(pair)
        counts = job["counts"]
        require(isinstance(counts, list) and len(counts) == 7 and all(number(n, 0, 200) for n in counts),
                f"{pair[1]} ca {pair[0]} cần đủ 7 ngày, mỗi ngày từ 0 đến 200 người.")
    require(any(any(j["counts"]) for j in data["demands"]), "Chưa có nhu cầu phân ca trong tuần.")
    ids = set()
    phone_numbers = set()
    for e in data["employees"]:
        fields(
            e,
            "id name skills targetHours targetNights unavailable wishes",
            "previousEnd sdt status"
        )
        code = e["id"]
        require(label(code) and label(e["name"]) and code.casefold() not in ids,
                "Thiếu tên, mã nhân viên hoặc mã bị trùng.")
        ids.add(code.casefold())
        if "sdt" in e:
            phone = e["sdt"]
            require(
                isinstance(phone, str) and len(phone) == 10
                and phone.isascii() and phone.isdigit() and phone not in phone_numbers,
                f"{code} cần số điện thoại gồm 10 chữ số, không trùng."
            )
            phone_numbers.add(phone)
        if "status" in e:
            require(e["status"] in ("Đang làm", "Đã nghỉ"),
                    f"{code} có trạng thái không hợp lệ.")
        skills = e["skills"]
        require(isinstance(skills, list) and skills and all(map(label, skills))
                and len(set(skills)) == len(skills), f"{code} cần vị trí làm việc hợp lệ, không trùng.")
        require(number(e["targetHours"], 0, 168) and number(e["targetNights"], 0, 7),
                f"Kiểm tra số giờ và số ca tối của {code}.")
        if e.get("previousEnd") is not None:
            try:
                end = datetime.fromisoformat(e["previousEnd"])
                require(end.tzinfo is None and end.date() <= start, "")
            except (TypeError, ValueError):
                raise ValueError(f"Giờ kết thúc ca trước của {code} không hợp lệ.") from None
        away, wishes = set(), set()
        for key in ("unavailable", "wishes"):
            require(isinstance(e[key], list), f"Kiểm tra đăng ký ca của {code}.")
            for item in e[key]:
                fields(item, "day", "shift")
                d, s = item["day"], item.get("shift")
                require(number(d, 1, 7) and (s is None or label(s) and s in shifts),
                        f"{code} có ngày hoặc ca không hợp lệ.")
                if key == "unavailable":
                    require((d, s) not in away, f"{code} có thời gian vắng bị trùng.")
                    away.add((d, s))
                else:
                    require(d not in wishes, f"{code} có hai nguyện vọng ngày {d}.")
                    require(s is None or ((d, s) not in away and (d, None) not in away),
                            f"{code} đăng ký ca trùng thời gian vắng ngày {d}.")
                    wishes.add(d)


def unique_keys(pairs):
    obj = dict(pairs)
    require(len(obj) == len(pairs), "Tệp có thông tin bị lặp.")
    return obj


def validate_data(document):
    require(len(document) <= MAX_BYTES, "Tệp vượt quá 1 MB.")
    try:
        data = json.loads(document.decode("utf-8-sig"), object_pairs_hook=unique_keys)
    except (UnicodeError, json.JSONDecodeError, RecursionError) as exc:
        raise ValueError("Không đọc được tệp. Hãy kiểm tra lại theo tệp mẫu.") from exc
    check(data)
    return data


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("python core/validate_data.py datasets/medium.json")
    if __package__:
        from .data_manager import read_data
    else:
        from data_manager import read_data
    try:
        read_data(sys.argv[1])
    except (ValueError, OSError) as error:
        sys.exit(str(error))
    print("OK")
