"""GUI smoke test using only generated profiles and a temporary directory."""
from pathlib import Path
import struct
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from zipfile import ZipFile

import ezdxf
from x3p_gui import TkinterDnD, Viewer, dxf_filename, enable_native_dpi, load_profile, render_profile


def fixture(path, values):
    with ZipFile(path, "w") as archive:
        archive.writestr("main.xml", f"""<profile><FeatureType>PRF</FeatureType>
            <SizeX>{len(values)}</SizeX><SizeY>1</SizeY><SizeZ>1</SizeZ>
            <CX><AxisType>I</AxisType><Increment>0.001</Increment></CX>
            <CY><AxisType>I</AxisType></CY><CZ><DataType>D</DataType></CZ></profile>""")
        archive.writestr("bindata/data.bin", struct.pack(f"<{len(values)}d", *values))


class GuiTest(unittest.TestCase):
    def test_gallery_loads_only_displayed_file(self):
        root = TkinterDnD.Tk()
        self.addCleanup(root.destroy)
        ui = Viewer(root)
        root.update()
        with tempfile.TemporaryDirectory() as tmp:
            a, b, bad = [Path(tmp)/s for s in ("A.x3p", "other/A.x3p", "bad.x3p")]
            b.parent.mkdir()
            fixture(a, [0, .001, 0])
            fixture(b, [0, .002, 0])
            bad.touch()
            with patch("x3p_gui.load_profile", wraps=load_profile) as read:
                ui.add([a, b, bad])
                self.assertIn("1/3 · A.x3p", ui.status.get())
                self.assertTrue(ui.prev.instate(["disabled"]))
                self.assertNotEqual(*ui.files.cget("values")[:2])
                old_image = str(ui.preview)
                ui.next.invoke()
                self.assertEqual(ui.active, b)
                self.assertNotIn(old_image, root.image_names())
                ui.prev.invoke()
                self.assertEqual(ui.files.current(), 0)
                ui.files.current(2)
                ui.files.event_generate("<<ComboboxSelected>>")
                self.assertIn("3/3 · bad.x3p", ui.status.get())
                self.assertTrue(ui.next.instate(["disabled"]))
                self.assertTrue(ui.button.instate(["disabled"]))
                self.assertIsNone(ui.preview)
                self.assertFalse(ui.points)
                self.assertEqual([c.args[0] for c in read.call_args_list], [a, b, a, bad])

    def test_name_cannot_change_folder(self):
        for invalid in ("", "..", "../profil", r"..\profil", "C:profil", "aux.dxf", ".dxf"):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                dxf_filename(invalid)
        self.assertEqual(dxf_filename("Müller 1.2.DXF"), "Müller 1.2.dxf")

    def test_antialias_and_responsive_layout(self):
        enable_native_dpi()
        root = TkinterDnD.Tk()
        self.addCleanup(root.destroy)
        ui = Viewer(root)
        ui.points = [(0., 0.), (2., 1.)]
        for width, stacked in ((380, True), (1000, False)):
            root.geometry(f"{width}x480")
            root.update()
            ui.draw()
            self.assertEqual(int(ui.button.grid_info()["row"]), int(stacked))
            self.assertLessEqual(ui.button.winfo_rootx() + ui.button.winfo_width(),
                                 root.winfo_rootx() + root.winfo_width())
            self.assertEqual(ui.preview.width(), ui.canvas.winfo_width())
            self.assertEqual(ui.preview.height(), ui.canvas.winfo_height())
        for ratio in (1, 1.5, 2):
            image = render_profile(ui.points, 320, 180, ratio)
            self.assertGreater(len(image.getcolors()), 2)  # partial pixel coverage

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
                with patch("x3p_gui.simpledialog.askstring", return_value=out.stem):
                    ui.export()
                self.assertFalse(b.with_suffix(".dxf").exists())
                line, = ezdxf.readfile(out).modelspace().query("LWPOLYLINE")
                self.assertEqual(list(line.get_points("xy")), ui.points)
                self.assertAlmostEqual(ui.points[1][1], 4/3)
                other = Path(tmp)/"Ziel"
                other.mkdir()
                ui.same_folder.set(False)
                with patch("x3p_gui.filedialog.askdirectory", return_value=""):
                    ui.same.set(True)
                    ui.export()
                    self.assertFalse(b.with_suffix(".dxf").exists())
                with patch("x3p_gui.filedialog.askdirectory", return_value=str(other)) as choose_dir:
                    ui.export()
                    self.assertTrue((other/"B.dxf").is_file())
                    ui.same.set(False)
                    with patch("x3p_gui.simpledialog.askstring", return_value=None):
                        ui.export()
                    choose_dir.assert_called_once()
                    with patch("x3p_gui.simpledialog.askstring", return_value="Eigener Name.dxf"):
                        ui.export()
                    self.assertTrue((other/out.name).is_file())
            ui.add([bad])
            self.assertFalse(ui.canvas.find_all())
            self.assertTrue(ui.button.instate(["disabled"]))


if __name__ == "__main__":
    unittest.main()
