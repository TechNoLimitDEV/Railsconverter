"""Read ZDSimulator's linked TRK records and track-relative DAT files."""

import math
import re
from pathlib import Path


def lines(path):
    raw = path.read_bytes()
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        text = raw.decode("utf-16")
    else:
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = raw.decode("cp1251")
    for number, row in enumerate(text.splitlines(), 1):
        row = row.split(";", 1)[0].strip()
        if row and not row.startswith(("#", "//")):
            yield number, row


def tracks(path, warnings):
    records = {}
    for number, row in lines(path):
        fields = [f.strip() for f in row.split(",")] if "," in row else row.split()
        if len(fields) == 10:
            fields.insert(8, "")
        try:
            if len(fields) != 11:
                raise ValueError("ожидалось 11 полей TRK")
            coords = list(map(float, fields[:6]))
            if not all(math.isfinite(v) for v in coords):
                raise ValueError("нечисловая координата")
            records[len(records) + 1] = dict(
                start=coords[:3],
                end=coords[3:],
                prev=int(fields[6]),
                next=int(fields[7]),
                arrow=fields[8],
                voltage=int(fields[9]),
                ordinate=float(fields[10]),
            )
            if not math.isfinite(records[len(records)]["ordinate"]):
                raise ValueError("неверный пикет")
        except ValueError as exc:
            raise ValueError(f"{path.name}, строка {number} — {exc}") from exc
    if not records:
        raise ValueError(f"{path.name} пуст")
    order, seen = [], set()
    current = 1
    while current != -2:
        if current in seen or current not in records:
            raise ValueError(
                f"{path.name} — цикл или неверная ссылка на секцию {current}"
            )
        rec = records[current]
        if rec["prev"] != (order[-1] if order else -1):
            warnings.append(
                f"{path.name} — обратная ссылка секции {current} расходится с прямой"
            )
        order.append(current)
        seen.add(current)
        current = rec["next"]
    if len(order) != len(records):
        raise ValueError(
            f"{path.name} — {len(records) - len(order)} секций вне цепочки"
        )
    return [records[k] for k in order]


def read(folder):
    folder = Path(folder)
    files = {p.name.lower(): p for p in folder.iterdir() if p.is_file()}
    if "route1.trk" not in files:
        raise ValueError("Выберите каталог маршрута с файлом route1.trk")
    result = dict(name=folder.resolve().name, tracks=[], warnings=[], skipped=[])
    warnings = result["warnings"]
    used = set()
    for num in (1, 2):
        filename = f"route{num}.trk"
        if filename not in files:
            continue
        if num == 2 and not files[filename].stat().st_size:
            warnings.append("Пустой route2.trk пропущен")
            continue
        recs = tracks(files[filename], warnings)
        used.add(filename)
        if num == 1:
            x0, z0, _ = recs[0]["start"]
            result["origin"] = [x0, z0]

        def xyz(p):
            return [p[0] - x0, p[2], p[1] - z0]

        points = [[*xyz(recs[0]["start"]), 0.0]]
        track = dict(
            number=num,
            points=points,
            voltage=[],
            ordinates=[],
            signals=[],
            speeds=[],
            arrows=[],
        )
        result["tracks"].append(track)
        for i, rec in enumerate(recs):
            end = recs[i + 1]["start"] if i + 1 < len(recs) else rec["end"]
            gap = math.dist(end, rec["end"])
            if gap > 0.001:
                warnings.append(
                    f"{filename} секция {i + 1} — стык смещён на {gap:.3f} м по ссылке next"
                )
            pt = xyz(end)
            length = math.dist(points[-1][:3], pt)
            if (
                not 0.01 <= length <= 5000
                or math.hypot(points[-1][0] - pt[0], points[-1][2] - pt[2]) < 0.01
            ):
                raise ValueError(
                    f"{filename} секция {i + 1} — недопустимая длина или вертикальный путь"
                )
            if max(map(abs, pt)) > 1000000 or points[-1][3] + length > 1200000:
                raise ValueError("Маршрут выходит за пределы поддерживаемого размера")
            points.append([*pt, points[-1][3] + length])
            track["voltage"].append(rec["voltage"])
            track["ordinates"].append(rec["ordinate"])
            if rec["arrow"] not in ("", "0", "--"):
                track["arrows"].append([i + 1, rec["arrow"]])
        if track["arrows"]:
            warnings.append(f"{filename} — команды стрелок сохранены только в отчёте")
        for suffix in ("", "_reverse"):
            key = f"svetofor{num}{suffix}.dat"
            if key not in files:
                continue
            used.add(key)
            reverse = (num == 2) != bool(suffix)
            for n, row in lines(files[key]):
                parts = re.split(r"[\s,]+", row)
                if (
                    len(parts) < 2
                    or not parts[0].isdigit()
                    or not 1 <= int(parts[0]) <= len(recs)
                ):
                    warnings.append(f"{key}:{n} — пропущен сигнал с неверной привязкой")
                    continue
                index = int(parts[0]) - 1
                track["signals"].append(
                    dict(
                        index=index,
                        reverse=reverse,
                        type=parts[1],
                        label=" ".join(parts[2:]),
                        distance=points[index][3],
                    )
                )
        track["signals"].sort(key=lambda entry: entry["index"])
        key = f"speeds{num}.dat"
        if key in files:
            used.add(key)
            for n, row in lines(files[key]):
                try:
                    a, b, v = re.split(r"[\s,]+", row)[:3]
                    a, b, v = max(1, int(a)), max(1, int(b)), float(v)
                    if max(a, b) > len(recs) or not 0 < v < 600:
                        raise ValueError
                    track["speeds"].append([a, b, v])
                except ValueError:
                    warnings.append(f"{key}:{n} — пропущено неверное ограничение")
    result["skipped"] = sorted(p.name for k, p in files.items() if k not in used)
    if len({abs(v) for t in result["tracks"] for v in t["voltage"]}) > 1:
        warnings.append(
            "Смешанная электрификация. Исходные значения по секциям сохранены в отчёте."
        )
    return result
