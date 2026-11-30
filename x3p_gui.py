"""Local X3P profile viewer and explicit, single-profile DXF export."""
import math
import os
import re
from pathlib import Path
import tempfile
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk

from PIL import Image, ImageDraw, ImageOps, ImageTk
from tkinterdnd2 import DND_FILES, TkinterDnD
from x3p_convert import X3P, _detrend, dxf_points, save_dxf_points


def enable_native_dpi():
    """Request physical pixels before creating the first Tk window on Windows."""
    if os.name == "nt":
        import ctypes
        try:
            ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
        except AttributeError:  # Older Windows without per-monitor v2
            ctypes.windll.user32.SetProcessDPIAware()


def render_profile(points, width, height, dpi_scale):
    """Fit the unmodified polyline isotropically; antialias only the display."""
    # Use a grayscale coverage mask to keep memory bounded on large displays.
    factor = min(3, max(1, math.isqrt(40_000_000 // (width * height))))
    mask = Image.new("L", (width * factor, height * factor))
    draw = ImageDraw.Draw(mask)
    pad = min(12 * dpi_scale, width / 4, height / 4)
    x0, x1 = points[0][0], points[-1][0]  # dxf_points sorts by X
    z0, z1 = min(p[1] for p in points), max(p[1] for p in points)
    dx, dz = x1 - x0, z1 - z0
    scale = min((width-2*pad)/dx if dx else math.inf, (height-2*pad)/dz if dz else math.inf)
    stroke = max(1, round(1.6 * dpi_scale * factor))
    if math.isfinite(scale):
        coords = [(((width-dx*scale)/2+(x-x0)*scale)*factor,
                   ((height+dz*scale)/2-(z-z0)*scale)*factor) for x, z in points]
        draw.line(coords, fill=255, width=stroke)
    else:
        cx, cy = mask.width / 2, mask.height / 2
        draw.ellipse((cx-stroke, cy-stroke, cx+stroke, cy+stroke), fill=255)
    coverage = mask.resize((width, height), Image.Resampling.LANCZOS)
    return ImageOps.colorize(coverage, "#f6fafb", "#087e83")


def load_profile(path):
    profile = X3P(path.read_bytes())
    if profile.size_y != 1 or profile.size_z != 1 or profile.feature not in (None, "PRF"):
        raise ValueError("Nur eindimensionale Linienprofile werden unterstützt.")
    valid = [p for p in profile.read_matrix() if all(map(math.isfinite, p.values()))]
    if len(valid) < 2:
        raise ValueError("Das Profil enthält weniger als zwei gültige Punkte.")
    return dxf_points(_detrend(valid), zh=1, center=True)


def dxf_filename(value):
    """Accept a filename, never a path (including Windows drives and streams)."""
    name = value.strip()
    stem = name[:-4] if name.lower().endswith(".dxf") else name
    if (not stem or stem.endswith((".", " ")) or re.search(r'[<>:"/\\|?*\x00-\x1f]', stem)
            or re.match(r"^(CON|PRN|AUX|NUL|CONIN\$|CONOUT\$|(?:COM|LPT)[0-9¹²³]) *(?:\.|$)", stem, re.I)):
        raise ValueError("Bitte nur einen gültigen Dateinamen eingeben, keinen Pfad.")
    return stem + ".dxf"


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
        self.index = -1
        self.points = []
        self.active = None
        root.title("X3P · Profil nach DXF")
        self.pending_draw = None
        self.preview = None
        ratio = root.winfo_fpixels("1i") / 96
        sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
        root.geometry(f"{min(round(880*ratio), int(sw*.9))}x{min(round(600*ratio), int(sh*.84))}")
        frame = ttk.Frame(root, padding="9p")
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text="Messprofile", font=("TkDefaultFont", 16, "bold")).pack(anchor="w")
        hint = ttk.Label(frame, text="X3P-Dateien hierher ziehen oder aus einem beliebigen Ordner hinzufügen.")
        hint.pack(anchor="w")
        ttk.Button(frame, text="Dateien hinzufügen …", command=self.choose).pack(anchor="w", pady=6)
        self.files = ttk.Combobox(frame, state="disabled", height=12)
        self.files.pack(fill="x")
        self.files.bind("<<ComboboxSelected>>", lambda _: self.select(self.files.current()))
        self.status = tk.StringVar(value="Noch kein Profil ausgewählt.")
        status = ttk.Label(frame, textvariable=self.status)
        status.pack(anchor="w", pady=("6p", "2p"))
        gallery = ttk.Frame(frame)
        self.prev = ttk.Button(gallery, text="◀", width=3, state="disabled", command=lambda: self.step(-1))
        self.next = ttk.Button(gallery, text="▶", width=3, state="disabled", command=lambda: self.step(1))
        self.prev.pack(side="left")
        self.next.pack(side="right")
        self.canvas = tk.Canvas(gallery, background="#f6fafb", highlightthickness=0, height=1, width=1)
        row = ttk.Frame(frame)
        row.pack(side="bottom", fill="x", pady=("5p", 0))
        gallery.pack(fill="both", expand=True)
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<Configure>", self.schedule_draw)
        root.bind("<Left>", lambda _: self.step(-1))
        root.bind("<Right>", lambda _: self.step(1))
        self.same = tk.BooleanVar(value=True)
        self.same_folder = tk.BooleanVar(value=True)
        self.last_folder = None
        options = ttk.Frame(row)
        options.grid(row=0, column=0, sticky="w")
        ttk.Checkbutton(options, variable=self.same, text="Namen der X3P übernehmen").pack(anchor="w")
        ttk.Checkbutton(options, variable=self.same_folder, text="Im Ordner der X3P speichern").pack(anchor="w")
        self.button = ttk.Button(row, text="Ausgewähltes Profil exportieren …", command=self.export, state="disabled")
        self.button.grid(row=0, column=1, sticky="e")
        row.columnconfigure(1, weight=1)

        def reflow(event):
            narrow = event.width < options.winfo_reqwidth() + self.button.winfo_reqwidth() + 12
            self.button.grid_configure(row=int(narrow), column=int(not narrow), sticky="w" if narrow else "e")
            for label in (hint, status):
                label.configure(wraplength=max(1, event.width))

        row.bind("<Configure>", reflow)
        # Leave room for the stacked controls and a useful preview on resize.
        root.update_idletasks()
        root.minsize(min(max(options.winfo_reqwidth(), self.button.winfo_reqwidth()) + round(32*ratio),
                         int(sw*.9)), min(round(390*ratio), int(sh*.84)))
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
            if first is None:
                first = self.paths.index(path)
        if first is not None:
            self.files.configure(values=[f"{i}. {p.name}  —  {p.parent}"
                                         for i, p in enumerate(self.paths, 1)], state="readonly")
            self.select(first)
        if skipped:
            messagebox.showwarning("Auswahl", "Nur vorhandene .x3p-Dateien wurden hinzugefügt.")

    def step(self, delta):
        self.select(self.index + delta)
        return "break"

    def select(self, index):
        if not 0 <= index < len(self.paths):
            return
        path = self.paths[index]
        self.index = index
        self.files.current(index)
        self.prev.state(["!disabled" if index > 0 else "disabled"])
        self.next.state(["!disabled" if index + 1 < len(self.paths) else "disabled"])
        caption = f"{index + 1}/{len(self.paths)} · {path.name}"
        if self.active != path:
            # Release both representations before reading the next file (also on error).
            self.points = []
            self.active = None
            self.button.configure(state="disabled")
            self.canvas.delete("all")
            self.preview = None
            try:
                self.points = load_profile(path)
            except Exception as exc:
                self.status.set(f"{caption} · Keine Vorschau: {exc}")
                return
            self.active = path
            self.draw()
            self.button.configure(state="normal")
        self.status.set(f"{caption} · {len(self.points)} Punkte · X/Z in mm · zentriert, Trend entfernt")

    def schedule_draw(self, event):
        if self.pending_draw is not None:
            self.root.after_cancel(self.pending_draw)
        self.pending_draw = self.root.after(45, self.draw)

    def draw(self):
        if self.pending_draw is not None:
            self.root.after_cancel(self.pending_draw)
            self.pending_draw = None
        c = self.canvas
        c.delete("all")
        self.preview = None
        if not self.points:
            return
        w, h = c.winfo_width(), c.winfo_height()
        if min(w, h) <= 24:
            return
        bitmap = render_profile(self.points, w, h, c.winfo_fpixels("1i") / 96)
        self.preview = ImageTk.PhotoImage(bitmap, master=c)
        c.create_image(0, 0, image=self.preview, anchor="nw")

    def export(self):
        if self.active is None:
            return
        folder = self.active.parent
        name = self.active.with_suffix(".dxf").name
        if not self.same.get():
            choice = simpledialog.askstring("DXF-Dateiname", "Dateiname (ohne Ordner):",
                                            initialvalue=name, parent=self.root)
            if choice is None:
                return
            try:
                name = dxf_filename(choice)
            except ValueError as exc:
                messagebox.showerror("Dateiname", str(exc))
                return
        if not self.same_folder.get():
            choice = filedialog.askdirectory(title="Zielordner für die DXF wählen",
                                             initialdir=self.last_folder or folder,
                                             mustexist=True, parent=self.root)
            if not choice:
                return
            folder = self.last_folder = Path(choice)
        dest = folder / name
        if dest.exists() and not messagebox.askyesno("DXF ersetzen?", f"Vorhandene Datei ersetzen?\n{dest}"):
            return
        try:
            export_profile(self.points, dest)
        except Exception as exc:
            messagebox.showerror("Export fehlgeschlagen", str(exc))
            return
        messagebox.showinfo("DXF gespeichert", str(dest))


if __name__ == "__main__":
    enable_native_dpi()
    root = TkinterDnD.Tk()
    Viewer(root)
    root.mainloop()
