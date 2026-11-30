"""Local X3P profile viewer and explicit, single-profile DXF export."""
import math
import os
from pathlib import Path
import tempfile
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from tkinterdnd2 import DND_FILES, TkinterDnD
from x3p_convert import X3P, _detrend, dxf_points, save_dxf_points


def load_profile(path):
    profile = X3P(path.read_bytes())
    if profile.size_y != 1 or profile.size_z != 1 or profile.feature not in (None, "PRF"):
        raise ValueError("Nur eindimensionale Linienprofile werden unterstützt.")
    valid = [p for p in profile.read_matrix() if all(map(math.isfinite, p.values()))]
    if len(valid) < 2:
        raise ValueError("Das Profil enthält weniger als zwei gültige Punkte.")
    return dxf_points(_detrend(valid), zh=1, center=True)


def export_profile(points, dest):
    # Do not truncate an existing drawing if serialization fails.
    with tempfile.NamedTemporaryFile(dir=dest.parent, suffix=".dxf", delete=False) as f:
        tmp = Path(f.name)
    try:
        save_dxf_points(points, tmp)
        os.replace(tmp, dest)
    finally:
        tmp.unlink(missing_ok=True)


class Viewer:
    def __init__(self, root):
        self.root = root
        self.paths = []
        self.points = []
        self.active = None
        root.title("X3P · Profil nach DXF")
        root.minsize(580, 420)
        frame = ttk.Frame(root, padding=16)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text="Messprofile", font=("TkDefaultFont", 16, "bold")).pack(anchor="w")
        ttk.Label(frame, text="X3P-Dateien hierher ziehen oder aus einem beliebigen Ordner hinzufügen.").pack(anchor="w")
        ttk.Button(frame, text="Dateien hinzufügen …", command=self.choose).pack(anchor="w", pady=6)
        self.files = tk.Listbox(frame, height=4, exportselection=False)
        self.files.pack(fill="x")
        self.files.bind("<<ListboxSelect>>", lambda _: self.select())
        self.status = tk.StringVar(value="Noch kein Profil ausgewählt.")
        ttk.Label(frame, textvariable=self.status).pack(anchor="w", pady=(12, 4))
        self.canvas = tk.Canvas(frame, background="#f6fafb", highlightthickness=0, height=250)
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<Configure>", lambda _: self.draw())
        row = ttk.Frame(frame)
        row.pack(fill="x", pady=(10, 0))
        self.same = tk.BooleanVar(value=True)
        ttk.Checkbutton(row, variable=self.same, text="Namen der X3P übernehmen").pack(side="left")
        self.button = ttk.Button(row, text="Ausgewähltes Profil exportieren …", command=self.export, state="disabled")
        self.button.pack(side="right")
        root.drop_target_register(DND_FILES)
        root.dnd_bind("<<Drop>>", self.drop)

    def drop(self, event):
        self.add(self.root.tk.splitlist(event.data))
        return "copy"

    def choose(self):
        self.add(filedialog.askopenfilenames(filetypes=[("Messprofile", "*.x3p")]))

    def add(self, paths):
        first = None
        skipped = False
        for value in paths:
            path = Path(value)
            if path.suffix.lower() != ".x3p" or not path.is_file():
                skipped = True
                continue
            if path not in self.paths:
                self.paths.append(path)
                self.files.insert("end", str(path))
            if first is None:
                first = self.paths.index(path)
        if first is not None:
            self.files.selection_clear(0, "end")
            self.files.selection_set(first)
            self.files.see(first)
            self.select()
        if skipped:
            messagebox.showwarning("Auswahl", "Nur vorhandene .x3p-Dateien wurden hinzugefügt.")

    def select(self):
        self.points = []
        self.active = None
        self.button.configure(state="disabled")
        self.canvas.delete("all")
        indices = self.files.curselection()
        if not indices:
            return
        path = self.paths[indices[0]]
        try:
            self.points = load_profile(path)
        except Exception as exc:
            self.status.set(f"Keine Vorschau: {exc}")
            return
        self.active = path
        self.status.set(f"DXF-Vorschau · {len(self.points)} Punkte · X/Z in mm · zentriert, Trend entfernt")
        self.draw()
        self.button.configure(state="normal")

    def draw(self):
        c = self.canvas
        c.delete("all")
        if not self.points:
            return
        w, h = c.winfo_width(), c.winfo_height()
        if min(w, h) <= 24:
            return
        xs, zs = zip(*self.points)
        x0, z0 = min(xs), min(zs)
        dx, dz = max(xs)-x0, max(zs)-z0
        scale = min((w-24)/dx if dx else math.inf, (h-24)/dz if dz else math.inf)
        if not math.isfinite(scale):
            c.create_oval(w/2-2, h/2-2, w/2+2, h/2+2, fill="#087e83")
            return
        coords = []
        for x, z in self.points:
            coords.extend(((w-dx*scale)/2+(x-x0)*scale, (h+dz*scale)/2-(z-z0)*scale))
        c.create_line(coords, fill="#087e83", width=2)

    def export(self):
        if self.active is None:
            return
        dest = self.active.with_suffix(".dxf")
        if self.same.get():
            if dest.exists() and not messagebox.askyesno("DXF ersetzen?", f"Vorhandene Datei ersetzen?\n{dest}"):
                return
        else:
            choice = filedialog.asksaveasfilename(initialdir=dest.parent, initialfile=dest.name,
                                                  defaultextension=".dxf", filetypes=[("DXF", "*.dxf")])
            if not choice:
                return
            dest = Path(choice)
        if dest.suffix.lower() != ".dxf":
            messagebox.showerror("Export", "Bitte einen Dateinamen mit der Endung .dxf wählen.")
            return
        try:
            export_profile(self.points, dest)
        except Exception as exc:
            messagebox.showerror("Export fehlgeschlagen", str(exc))
            return
        messagebox.showinfo("DXF gespeichert", str(dest))


if __name__ == "__main__":
    root = TkinterDnD.Tk()
    Viewer(root)
    root.mainloop()
