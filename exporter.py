"""Build an isolated Open Rails content root. No edits to installed simulators."""

import json
import math
import re
import shutil
from collections import defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

from assets import materials, mesh, simisa
from terrain import _world_filename, tile, write_tile


def pos(point):
    x, y, z = point[:3]
    tx, tz = tile(x, z)
    return tx, tz, x - 2048 * tx, y, z - 2048 * tz


def location(point):
    return "%d %d %.5f %.5f %.5f" % pos(point)


def angles(a, b):
    dx, dy, dz = [v - u for u, v in zip(a[:3], b[:3])]
    return math.atan2(dx, dz), -math.atan2(dy, math.hypot(dx, dz))


class Content:
    def __init__(self, root, r):
        self.root = root
        self.route = root / "ROUTES/RailsConverter"
        self.r = r
        self.name = re.sub(r'["()\\\r\n]', "'", r["name"]) or "ZDS"
        self.electric = any(v for t in r["tracks"] for v in t["voltage"])
        self.world = defaultdict(list)
        self.items = []
        self.nodes = {}
        self.sections = []
        self.shapes = []
        self.cache = {}
        self.tiles = set()
        for path in [
            "WORLD",
            "TILES",
            "TERRTEX",
            "SHAPES",
            "TEXTURES",
            "PATHS",
            "OpenRails",
            "ENVFILES/TEXTURES",
            "SOUND",
            "ACTIVITIES",
            "SERVICES",
            "TRAFFIC",
            "LO_TILES",
        ]:
            (self.route / path).mkdir(parents=True)
        for path in [
            "GLOBAL/SHAPES",
            "GLOBAL/TEXTURES",
            "TRAINS/CONSISTS",
            "TRAINS/TRAINSET",
        ]:
            (root / path).mkdir(parents=True)

    def add(self, kind, name, point, yaw=0, pitch=0, extra=""):
        tx, tz, x, y, z = pos(point)
        lst = self.world[tx, tz]
        uid = len(lst) + 1
        a, b = yaw / 2, pitch / 2
        q = (
            math.cos(a) * math.sin(b),
            math.sin(a) * math.cos(b),
            -math.sin(a) * math.sin(b),
            math.cos(a) * math.cos(b),
        )
        filename = f"FileName ( {name}.s )"
        lst.append(
            f"{kind} ( UiD ( {uid} ) {filename} {extra} StaticFlags ( 00000000 ) "
            f"Position ( {x:.5f} {y:.5f} {z:.5f} ) QDirection ( {' '.join('%.9f' % v for v in q)} ) VDbId ( 0 ) )"
        )
        return uid

    def box(self, kind, texture, point, width, height, length, yaw=0, pitch=0):
        w, h, l = (max(0.01, round(v, 2)) for v in (width, height, length))
        key = (kind, w, h, l)
        if key not in self.cache:
            name = f"RC{kind}{len(self.cache)}"
            mesh(
                self.route / "SHAPES" / (name + ".s"),
                texture,
                [(-w / 2, 0, 0, w / 2, h, l)],
            )
            self.cache[key] = name
        self.add("Static", self.cache[key], point, yaw, pitch)

    def track(self, a, b, voltage, number):
        length = round(math.dist(a, b), 5)
        if length < 0.001:
            raise ValueError("Слишком короткая секция")
        if length not in self.cache:
            idx = len(self.sections) + 1
            name = f"RCtrack{idx}"
            self.sections.append(
                f"TrackSection ( {idx} SectionSize ( 1.52 {length:.5f} ) )"
            )
            self.shapes.append(
                f"TrackShape ( {idx} FileName ( {name}.s ) NumPaths ( 1 ) SectionIdx ( 1 0 0 0 0 {idx} ) )"
            )
            boxes = [
                (x - 0.04, -0.13, 0, x + 0.04, 0.005, length) for x in (-0.76, 0.76)
            ]
            mesh(self.root / "GLOBAL/SHAPES" / (name + ".s"), "RCmetal", boxes)
            self.cache[length] = idx
        idx = self.cache[length]
        yaw, pitch = angles(a, b)
        uid = self.add(
            "TrackObj",
            f"RCtrack{idx}",
            a,
            yaw,
            pitch,
            f"SectionIdx ( {idx} ) Elevation ( 0 )",
        )
        self.box(
            "bed", "RCdark", (a[0], a[1] - 0.36, a[2]), 3.3, 0.21, length, yaw, pitch
        )
        if voltage:
            side = -1 if number == 2 or voltage < 0 else 1
            self.box(
                "mast",
                "RCmetal",
                (
                    a[0] + side * 3 * math.cos(yaw),
                    a[1] - 0.4,
                    a[2] - side * 3 * math.sin(yaw),
                ),
                0.22,
                7,
                0.22,
            )
            self.box(
                "arm",
                "RCmetal",
                (
                    a[0] + side * 1.45 * math.cos(yaw),
                    a[1] + 6.1,
                    a[2] - side * 1.45 * math.sin(yaw),
                ),
                3.4,
                0.08,
                0.09,
                yaw,
            )
        tx, tz = pos(a)[:2]
        return (
            idx,
            uid,
            f"{idx} {idx} {tx} {tz} {uid} 0 1 00 {location(a)} {pitch:.9f} {yaw:.9f} 0",
        )

    def markers(self, track):
        refs = []
        for entry in track["signals"]:
            i = entry["index"]
            a, b = track["points"][i : i + 2]
            tx, tz, x, y, z = pos(a)
            reverse = int(entry["reverse"])
            uid = len(self.items)
            self.items.append(
                f"SignalItem ( TrItemId ( {uid} ) TrItemRData ( {x:.5f} {y:.5f} {z:.5f} {tx} {tz} ) "
                f"TrItemSData ( {a[3]:.4f} 00000000 ) TrSignalType ( 00000000 {reverse} 1 RC3 ) )"
            )
            refs.append(f"TrItemRef ( {uid} )")
            yaw = angles(a, b)[0] + reverse * math.pi
            p = (a[0] + 2.6 * math.cos(yaw), a[1], a[2] - 2.6 * math.sin(yaw))
            self.add(
                "Signal",
                "RCsignal",
                p,
                yaw + math.pi,
                0,
                f"SignalSubObj ( 00000001 ) SignalUnits ( 1 SignalUnit ( 0 TrItemId ( 0 {uid} ) ) )",
            )
        return f"TrItemRefs ( {len(refs)} {' '.join(refs)} )"

    def convert_track(self, track):
        pts = [p[:3] for p in track["points"]]
        number = track["number"]
        left = 3 * number - 2
        v, right = left + 1, left + 2
        segs = []
        for i, (a, b) in enumerate(zip(pts, pts[1:])):
            length = math.dist(a, b)
            parts = math.ceil(length / 250)
            prev = a
            for k in range(1, parts + 1):
                end = [u + (w - u) * k / parts for u, w in zip(a, b)]
                for point in (prev, end):
                    for dx in (-150, 150):
                        for dz in (-150, 150):
                            key = tile(point[0] + dx, point[2] + dz)
                            self.tiles.add(key)
                            self.near[key].add((tuple(prev), tuple(end)))
                segs.append((prev, *self.track(prev, end, track["voltage"][i], number)))
                prev = end
        refs = self.markers(track)
        sections = "\n".join(s[3] for s in segs)
        self.nodes[v] = (
            f"TrVectorNode ( TrVectorSections ( {len(segs)}\n{sections}\n ) {refs} ) "
            f"TrPins ( 1 1 TrPin ( {left} 0 ) TrPin ( {right} 1 ) )"
        )
        for node, direction, p, seg in [
            (left, 1, pts[0], segs[0]),
            (right, 0, pts[-1], segs[-1]),
        ]:
            tx, tz = pos(seg[0])[:2]
            self.nodes[node] = (
                f"TrEndNode ( 0 ) UiD ( {tx} {tz} {seg[2]} 0 {location(p)} 0 0 0 ) "
                f"TrPins ( 1 0 TrPin ( {v} {direction} ) )"
            )
        if number == 2:
            pts.reverse()

        def inset(a, b):
            t = min(0.1, 5 / math.dist(a, b))
            return [u + t * (w - u) for u, w in zip(a, b)]

        a, b = inset(pts[0], pts[1]), inset(pts[-1], pts[-2])
        simisa(
            self.route / f"PATHS/Route{number}.pat",
            "P0t",
            f"""TrackPDPs (
 TrackPDP ( {location(a)} 1 1 ) TrackPDP ( {location(b)} 1 1 ) )
TrackPath ( TrPathName ( Route{number} ) Name ( "{self.name} / {number}" )
 TrPathFlags ( 00000000 ) TrPathStart ( "Track {number} start" ) TrPathEnd ( "Track {number} end" )
 TrPathNodes ( 2 TrPathNode ( 00000000 1 4294967295 0 ) TrPathNode ( 00000000 4294967295 4294967295 1 ) ) )""",
        )

    def write(self):
        materials(self.root, self.route)
        self.near = defaultdict(set)
        for track in self.r["tracks"]:
            self.convert_track(track)
        nodes = "\n".join(
            f"TrackNode ( {i} {self.nodes[i]} )" for i in range(1, len(self.nodes) + 1)
        )
        simisa(
            self.route / "RailsConverter.tdb",
            "T0t",
            f"TrackDB ( Serial ( 1 ) TrackNodes ( {len(self.nodes)} {nodes} ) "
            f"TrItemTable ( {len(self.items)} {' '.join(self.items)} ) )",
        )
        simisa(
            self.root / "GLOBAL/tsection.dat",
            "T0t",
            f"TrackSections ( {len(self.sections) + 1} {' '.join(self.sections)} )\n"
            f"TrackShapes ( {len(self.shapes) + 1} {' '.join(self.shapes)} )",
        )
        shutil.copyfile(
            self.root / "GLOBAL/tsection.dat", self.route / "OpenRails/tsection.dat"
        )
        for key in sorted(self.tiles | set(self.world)):
            write_tile(self.route / "TILES", key, sorted(self.near[key]))
            simisa(
                self.route / "WORLD" / _world_filename(*key),
                "w0t",
                "Tr_Worldfile (\n" + "\n".join(self.world[key]) + "\n)",
            )
        env = " ".join(
            f"{s}{w} ( RC.env )"
            for s in ("Spring", "Summer", "Autumn", "Winter")
            for w in ("Clear", "Rain", "Snow")
        )
        simisa(
            self.route / "ENVFILES/RC.env",
            "w0t",
            "world ( world_water ( world_water_layers ( 0 ) ) world_sky ( world_sky_layers ( 0 ) ) )",
        )
        limit = max(
            (entry[2] for t in self.r["tracks"] for entry in t["speeds"]), default=80
        )
        simisa(
            self.route / "RailsConverter.trk",
            "r1t",
            f"""Tr_RouteFile (
 RouteID ( RailsConverter ) Name ( "{self.name}" ) Description ( "ZDSimulator / RailsConverter" )
 FileName ( RailsConverter ) Electrified ( {int(self.electric):08d} ) Mountains ( 00000000 )
 OverheadWireHeight ( 6 ) PassengerRuleSet ( 0 ) FreightRuleSet ( 0 ) SignalSet ( 0 )
 GantrySet ( 0 ) TrackGauge ( 1.52 ) Era ( 0 ) SpeedLimit ( {limit / 3.6:.5f} )
 Environment ( {env} ) TerrainErrorScale ( 1 ) RouteStart ( 0 0 0 0 )
 MilepostUnitsKilometers ( ) TempRestrictedSpeed ( 0 ) )""",
        )
        summary = dict(
            nodes=len(self.nodes),
            items=len(self.items),
            tiles=len(self.world),
            sections=len(self.sections),
            electric=self.electric,
            limit_kmh=limit,
        )
        report = dict(
            self.r,
            export=summary,
            version="0.1.0",
            limitations=[
                "Главные пути независимы. Стрелки и боковые пути не перенесены.",
                "Условные модели и поверхность. Нет оригинальных объектов, текстур и сценариев.",
                "Типы сигналов сведены к трём аспектам. Локальные ограничения только в отчёте.",
            ],
        )
        (self.root / "report.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2), encoding="utf8"
        )
        return summary


def convert(source, target):
    from zds import read

    target = Path(target).resolve()
    source = Path(source).resolve()
    if target == source or source in target.parents:
        raise ValueError("Выберите выходную папку вне исходного маршрута")
    if target.exists():
        raise FileExistsError(f"Уже существует {target}. Выберите новое имя.")
    result = read(source)
    with TemporaryDirectory(dir=target.parent) as tmp:
        staging = Path(tmp) / "content"
        summary = Content(staging, result).write()
        if target.exists():
            raise FileExistsError(str(target))
        staging.rename(target)
        return summary


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="ZDSimulator → Open Rails / MSTS")
    parser.add_argument("source")
    parser.add_argument("target")
    args = parser.parse_args()
    print(convert(args.source, args.target))
