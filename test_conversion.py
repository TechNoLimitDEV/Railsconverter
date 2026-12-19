import json
import tempfile
import unittest
from pathlib import Path

from exporter import convert
from zds import read


def fixture(folder):
    folder.mkdir()
    for n in (1, 2):
        x = n * 5
        (folder / f"route{n}.trk").write_text(
            f"{x},0,51,{x},100,52,-1,2,--,3,0;\n"
            f"{x},100,52,{x},200,52,1,3,0,3,100;\n"
            f"{x},200,52,{x + 1},300,51,2,-2,0,3,200;\n",
            encoding="utf8",
        )
        (folder / f"svetofor{n}.dat").write_bytes("2\tab_line\tЧ1\r\n".encode("cp1251"))


class Conversion(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.src = Path(tmp.name) / "Тест пути"
        fixture(self.src)
        self.out = Path(tmp.name) / "out"

    def test_export(self):
        stats = convert(self.src, self.out)
        self.assertEqual((stats["nodes"], stats["items"]), (6, 2))
        r = self.out / "ROUTES/RailsConverter"
        tdb = (r / "RailsConverter.tdb").read_text(encoding="utf16")
        for i in range(2):
            self.assertIn(f"TrSignalType ( 00000000 {i} 1 RC3 )", tdb)
            self.assertIn(f"TrItemRef ( {i} )", tdb)
        self.assertEqual(tdb.count("TrVectorSections ( 3"), 2)
        self.assertEqual(len(list((r / "PATHS").glob("*.pat"))), 2)
        files = list((r / "TILES").glob("*_y.raw"))
        self.assertTrue(files)
        self.assertTrue(all(f.stat().st_size == 131072 for f in files))
        report = json.loads((self.out / "report.json").read_text(encoding="utf8"))
        self.assertEqual(report["tracks"][0]["signals"][0]["label"], "Ч1")
        self.assertEqual(report["tracks"][1]["points"][1][:3], [5, 52, 100])
        for f in self.out.rglob("*"):
            if f.suffix in (".tdb", ".s", ".trk", ".w", ".pat", ".dat"):
                text = f.read_text(encoding="utf16")
                if f.suffix == ".s":
                    self.assertIn("colours ( 0 )", text)
                self.assertEqual(text.count("("), text.count(")"), f.name)

    def test_no_overwrite(self):
        self.out.mkdir()
        with self.assertRaises(FileExistsError):
            convert(self.src, self.out)
        with self.assertRaises(ValueError):
            convert(self.src, self.src / "export")

    def test_invalid_chain(self):
        f = self.src / "route1.trk"
        for value in [
            "0,0,0,0,1,0,-1,1,0,0,0;",
            "0,0,0,0,1,0,-1,3,0,0,0;",
            "NaN,0,0,0,1,0,-1,-2,0,0,0;",
            "oops",
        ]:
            f.write_text(value, encoding="utf8")
            with self.assertRaises(ValueError):
                convert(self.src, self.out)
            self.assertFalse(self.out.exists())

    def test_no_signals(self):
        for f in ["route2.trk", "svetofor1.dat", "svetofor2.dat"]:
            (self.src / f).unlink()
        self.assertEqual(convert(self.src, self.out)["items"], 0)

    def test_signal_report(self):
        (self.src / "svetofor1_reverse.dat").write_text(
            "2 ab_entr H\n999 ab_exit X", encoding="utf8"
        )
        r = read(self.src)
        self.assertTrue(r["warnings"])
        self.assertEqual(
            [s["reverse"] for s in r["tracks"][0]["signals"]], [False, True]
        )
