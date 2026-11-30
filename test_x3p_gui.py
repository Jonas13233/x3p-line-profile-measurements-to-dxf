"""GUI smoke test using only generated profiles and a temporary directory."""
from pathlib import Path
import struct
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from zipfile import ZipFile

import ezdxf
from x3p_gui import TkinterDnD, Viewer


def fixture(path, values):
    with ZipFile(path, "w") as archive:
        archive.writestr("main.xml", f"""<profile><FeatureType>PRF</FeatureType>
            <SizeX>{len(values)}</SizeX><SizeY>1</SizeY><SizeZ>1</SizeZ>
            <CX><AxisType>I</AxisType><Increment>0.001</Increment></CX>
            <CY><AxisType>I</AxisType></CY><CZ><DataType>D</DataType></CZ></profile>""")
        archive.writestr("bindata/data.bin", struct.pack(f"<{len(values)}d", *values))


class GuiTest(unittest.TestCase):
    def test_selected_only(self):
        root = TkinterDnD.Tk()
        self.addCleanup(root.destroy)
        ui = Viewer(root)
        root.update()
        with tempfile.TemporaryDirectory() as tmp:
            a, b, bad = (Path(tmp)/s for s in ("Profil (ä).x3p", "B.x3p", "bad.x3p"))
            fixture(a, [0, .001, 0])
            fixture(b, [0, .002, 0])
            bad.write_bytes(b"invalid")
            with patch("x3p_gui.filedialog.askopenfilenames", return_value=(a, b)):
                ui.choose()
            self.assertTrue(ui.canvas.find_all())
            self.assertFalse(list(Path(tmp).glob("*.dxf")))
            with patch("x3p_gui.messagebox.showinfo"):
                ui.export()
                old = a.with_suffix(".dxf").read_bytes()
                with patch("x3p_gui.messagebox.askyesno", return_value=False):
                    ui.export()
                self.assertEqual(old, a.with_suffix(".dxf").read_bytes())
                # Explorer delivers a Tcl list, not a whitespace-separated string.
                data = root.tk.call("format", "%s", root.tk.call("list", str(b), str(a)))
                self.assertEqual(ui.drop(SimpleNamespace(data=data)), "copy")
                self.assertEqual(ui.paths, [a, b])
                ui.same.set(False)
                out = Path(tmp)/"Eigener Name.dxf"
                with patch("x3p_gui.filedialog.asksaveasfilename", return_value=str(out)):
                    ui.export()
                self.assertFalse(b.with_suffix(".dxf").exists())
                line, = ezdxf.readfile(out).modelspace().query("LWPOLYLINE")
                self.assertEqual(list(line.get_points("xy")), ui.points)
                self.assertAlmostEqual(ui.points[1][1], 4/3)
            ui.add([bad])
            self.assertFalse(ui.canvas.find_all())
            self.assertTrue(ui.button.instate(["disabled"]))


if __name__ == "__main__":
    unittest.main()
