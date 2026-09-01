#!/usr/bin/env python3
"""
x3p-Konverter fuer Mahr/absolute-Achsen-Profil-Dateien (ISO 5436-2 / x3p).

Was er tut:
  - Entpackt eine .x3p (ZIP-Container), parst main.xml (Achsen, Matrixdimension, FeatureType).
  - Liest bindata/data.bin entsprechend der Achsen-Definition:
      * CX,CY == 'A' (absolute):  jeder Punkt = [X, Y, Z] (drei Werte, DataType-kodiert)
      * CX,CY == 'I' (incremental): nur Z-Werte, X/Y aus Increment+Offset (Index-basiert)
  - Wendet optionale Rotation/Offset der main.xml an.
  - Rekonstruiert ein samt Reguläres 1D-Profil oder 2D-Raster mit echten Xkoordinaten.
  - Ausgabe wahlweise:
      * --x3p  : neues valides .x3p mit CX/CY auf 'I' (incremental) umgestellt
                 -> damit in Gwyddion / MountainsMap / pyx3p / R-x3ptools oeffnbar
      * --csv  : XYZ-Export (X,Z fuer Profil; X,Y,Z fuer Raster)
      * --plt  : Text-Plot des Profils (ohne gp Abhaengigkeit)

Verwendung:
  python3 x3p_convert.py datei.x3p --csv ausgabe.csv
  python3 x3p_convert.py datei.x3p --x3p fuer_gw.x3p --plt
  python3 x3p_convert.py datei.x3p --dxf            # -> datei.dxf (gleicher Name wie die x3p)
  python3 x3p_convert.py datei.x3p --dxf beliebiger.dxf
  # Stapelverarbeitung (mehrere Dateien, auch mit Sonderzeichen/Zahlen im Namen):
  python3 x3p_convert.py a.x3p b.x3p c.x3p --dxf --center --detrend
  #   -> a.dxf, b.dxf, c.dxf  (Name jeder Ausgabe = Name der jeweiligen x3p)

Nur Python-Standardbibliothek (kein numpy noetig). Fuer CSV/Plot reicht stdlib
komplett; die Pfad-Logik ist Windows- und Linux-tauglich.
"""
import sys, os, io, re, zipfile, struct, math

def log(*a):
    print("[x3p]", *a, file=sys.stderr)

def _isfinite(v):
    """True wenn v keine NaN/Inf ist (stdlib-tauglich)."""
    import math
    try:
        return math.isfinite(v)
    except (TypeError, ValueError):
        return False

def parse_iso8601_double(s):
    return float(s) if s is not None else None

class X3P:
    def __init__(self, raw_bytes):
        self.raw = raw_bytes
        z = zipfile.ZipFile(io.BytesIO(raw_bytes))
        names = z.namelist()
        sname = [n for n in names if n.lower().endswith("main.xml")]
        if not sname:
            raise ValueError("Keine main.xml im x3p gefunden")
        xml = z.read(sname[0]).decode("utf-8", "replace")
        self.xml = xml
        self.parse_xml(xml)
        # data.bin suchen (Pfad kann backslash oder slash sein)
        dname = self._datalink
        cand = [n for n in names if n.replace("\\", "/").endswith("data.bin")]
        self.binfile = z.read(cand[0]) if cand else b""
        self.names = names

    @staticmethod
    def _inner(xml, tag):
        m = re.search(r"<%s>([^<]*)</%s>" % (tag, tag), xml, re.S)
        return m.group(1).strip() if m else None

    def _axis(self, xml, tag):
        blk = re.search(r"<%s>(.*?)</%s>" % (tag, tag), xml, re.S)
        if not blk:
            return {}
        b = blk.group(1)
        def f(t):
            m = re.search(r"<%s>([^<]*)</%s>" % (t, t), b, re.S)
            return m.group(1).strip() if m else None
        return {
            "type": f("AxisType"), "dtype": f("DataType"),
            "inc": parse_iso8601_double(f("Increment")),
            "off": parse_iso8601_double(f("Offset")),
        }

    def parse_xml(self, xml):
        self.feature = self._inner(xml, "FeatureType")
        self.revision = self._inner(xml, "Revision")
        self.size_x = int(self._inner(xml, "SizeX") or 0)
        self.size_y = int(self._inner(xml, "SizeY") or 0)
        self.size_z = int(self._inner(xml, "SizeZ") or 0)
        self._datalink = self._inner(xml, "PointDataLink")
        self.CX = self._axis(xml, "CX")
        self.CY = self._axis(xml, "CY")
        self.CZ = self._axis(xml, "CZ")
        self.rotation = self._rotation(xml)
        self.offset = self._offset(xml)

    def _rotation(self, xml):
        # <Rotation> mit <R11>..<R33> (3x3-Teilematrix). Nur lesen, wenn vorhanden.
        m = re.search(r"<Rotation>(.*?)</Rotation>", xml, re.S)
        if not m:
            return None
        b = m.group(1)
        vals = [float(x) for x in re.findall(r"<R\d+>([^<]+)</R\d+>", b)]
        return [vals[i:i+3] for i in range(0, len(vals), 3)] if len(vals) >= 9 else None

    def _offset(self, xml):
        m = re.search(r"<OffsetVector>(\s*<[^<]+>[^<]+</[^<]+>)+\s*</OffsetVector>", xml, re.S)
        if not m:
            return None
        vals = [float(x) for x in re.findall(r"<[^>]+>([^<]+)</[^>]+>", m.group(1))]
        return vals

    # --- datentrypde-mapping (ISO 5436-2: I,L,F,D) ---
    DTYPE = {"I": (2, "<h"), "L": (4, "<i"), "F": (4, "<f"), "D": (8, "<d")}

    def read_matrix(self):
        """Liefert Punkte als Liste von dicts {'x','y','z'} gemaess Achsen-Definition.
        Behandelt CX/CY 'I' (incremental) und 'A' (absolute)."""
        sz = self.size_x * self.size_y * self.size_z
        ax_t = (self.CX.get("type"), self.CY.get("type"))
        # DataType der Z-Achse (praktisch immer D); die anderen sollten gleich sein
        z_dt = self.CZ.get("dtype") or "D"
        zs, zw = self.DTYPE.get(z_dt, self.DTYPE["D"])

        pts = []
        if ax_t == ("I", "I"):
            # Nur Z-Werte im bin; X = off + i*inc (fuer i in [0..sizeX-1]), Y = off_y + j*inc_y
            incx = self.CX.get("inc") or 1.0
            offx = self.CX.get("off") or 0.0
            incy = self.CY.get("inc") or 1.0
            offy = self.CY.get("off") or 0.0
            n = sz
            needed = n * zs   # zs = Bytebreite
            raw = self.binfile[:needed]
            zz = struct.unpack("<%d%s" % (sz, zw[1:]), raw) if len(raw) >= needed else None
            if zz is None:
                raise ValueError("Datei zu kurz fuer %d Z-Werte" % sz)
            for j in range(self.size_y):
                for i in range(self.size_x):
                    pts.append({"x": offx + i * incx, "y": offy + j * incy, "z": zz[j * self.size_x + i]})
        elif ax_t in (("A", "A"), ("A", "I"), ("I", "A")):
            # absolute(r) Achse(n): jede Zelle traegt X,Y,Z (bzw. teil) als triplet
            per = 3 * zs   # zs = Bytebreite des Datentypen
            n = sz
            if len(self.binfile) < n * per:
                raise ValueError("data.bin zu kurz fuer absolute Punkte (brauche %d Bytes, habe %d)"
                                 % (n * per, len(self.binfile)))
            for p in range(n):
                x, y, z = struct.unpack_from("<3%s" % zw[1:], self.binfile, p * per)
                pts.append({"x": x, "y": y, "z": z})
        else:
            raise ValueError("Unsupported achsen-kombination: %r" % (ax_t,))
        return pts

    # --- Konvertierung + Ausgabe ---
    _DATA_DTYPE = {"D": "d", "F": "f", "L": "i", "I": "h"}

    def as_incremental_x3p(self, pts, out_path):
        """Schreibt neues .x3p mit CX/CY auf 'I' (incremental).
        Nimmt den Median der X-Schritte als Increment und min(X) als Offset.
        Z wird als einzelner DataValue-Block gespeichert; passt fuer Profile (sizeY=1)
        und generische Raster. Rotation/OffsetVektor der Quelle werden verworfen
        (Implementierungseinschraenkung), was fuer reine Kontur-Profile ok ist."""
        if not pts:
            raise ValueError("Keine Punkte zum Schreiben")
        # medianer Schritt in X
        xs = sorted(p["x"] for p in pts)
        dx = [xs[i+1] - xs[i] for i in range(len(xs)-1) if xs[i+1] - xs[i] > 1e-15]
        incx = xs[-1] - xs[0] if len(dx) == 0 else sum(dx)/len(dx)
        offx = xs[0]
        if incx <= 0:
            # nicht-monotone/entartete X -> einzeln auf Index-Ebene (?): wir forcieren 1
            incx = 1.0
        # Y: single row angenommen (sizeY==1) fuer Profil
        incy = self.CY.get("inc") or 1.0
        offy = min(p["y"] for p in pts) if pts else 0.0
        # sortiere nach (x,y) fuer eindeutige Reihenfolge
        order = sorted(range(len(pts)), key=lambda i: (pts[i]["x"], pts[i]["y"]))
        zs = [pts[i]["z"] for i in order]
        n = len(zs)
        # DataType der Z-Achse bleibt erhalten
        z_dt = self.CZ.get("dtype") or "D"
        fmt = "<%d%s" % (n, self._DATA_DTYPE.get(z_dt, "d"))
        bin_data = struct.pack(fmt, *zs)

        # --- main.xml neu aufbauen (incremental) ---
        import xml.sax.saxutils as sx
        esc = sx.escape
        def axis(tag, atype, dtype, inc, off):
            s = "<%s>\n<AxisType>%s</AxisType>\n<DataType>%s</DataType>\n" % (tag, atype, dtype)
            if atype == "I":
                s += "<Increment>%.16g</Increment>\n<Offset>%.16g</Offset>\n" % (inc, off)
            s += "</%s>" % tag
            return s
        xml = (
            '<?xml version="1.0" encoding="UTF-8" standalone="no" ?>\n'
            '<p:ISO5436_2 xmlns:p="http://www.opengps.eu/2008/ISO5436_2" '
            'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" '
            'xsi:schemaLocation="http://www.opengps.eu/2008/ISO5436_2 '
            'http://www.opengps.eu/2008/ISO5436_2/ISO5436_2.xsd">\n'
            '<Record1>\n<Revision>ISO5436 - 2000</Revision>\n'
            '<FeatureType>%s</FeatureType>\n<Axes>\n%s\n%s\n%s\n</Axes>\n</Record1>\n'
            '<Record2>\n<Date>%s</Date>\n<Creator>%s</Creator>\n<Instrument>%s</Instrument>\n'
            '<CalibrationDate>%s</CalibrationDate>\n<ProbingSystem></ProbingSystem>\n<Comment>%s</Comment>\n</Record2>\n'
            '<Record3>\n<MatrixDimension>\n<SizeX>%d</SizeX>\n<SizeY>%d</SizeY>\n<SizeZ>1</SizeZ>\n</MatrixDimension>\n'
            '<DataLink>\n<PointDataLink>bindata/data.bin</PointDataLink>\n'
            '<MD5ChecksumPointData>%s</MD5ChecksumPointData>\n</DataLink>\n</Record3>\n'
            '<Record4>\n<ChecksumFile>md5checksum.hex</ChecksumFile>\n</Record4>\n'
            '<VendorSpecificID>converted-from-abs</VendorSpecificID>\n</p:ISO5436_2>'
        ) % (
            esc(self.feature or "PRF"),
            axis("CX", "I", "D", incx, offx),
            axis("CY", "I", "D", incy, offy),
            axis("CZ", "A", z_dt, None, None),
            esc(self._tag_r("Date") or "converted"),
            esc(self._tag_r("Creator") or "x3p_convert"),
            esc(self._tag_r("Model") or ""),
            esc(self._tag_r("CalibrationDate") or "converted"),
            esc(self._tag_r("Comment") or "Konvertiert aus absoluter x3p"),
            self.size_x, self.size_y,
            hashlib_md5(bin_data).upper(),
        )
        import io as _io, zipfile as _z
        buf = _io.BytesIO()
        with _z.ZipFile(buf, "w", _z.ZIP_DEFLATED) as zf:
            zf.writestr("bindata/data.bin", bin_data)
            zf.writestr("main.xml", xml)
        with open(out_path, "wb") as f:
            f.write(buf.getvalue())
        return out_path

    def _tag_r(self, t):
        m = re.search(r"<%s>([^<]*)</%s>" % (t, t), self.xml, re.S)
        return m.group(1).strip() if m else ""

def hashlib_md5(b):
    import hashlib
    return hashlib.md5(b).hexdigest()

def _detrend(pts):
    """Entfernt linearen X-Trend aus Z (Midline/Ausgleichsgerade). Fuer Profile,
    bei denen die absolute Z-Koordinate von einer Steigung dominiert wird und die
    eigentliche Welligkeit (z.B. Gewindegang) erst danach sichtbar wird."""
    if len(pts) < 3:
        return pts
    xs = [p["x"] for p in pts]
    zs = [p["z"] for p in pts]
    n = len(pts)
    mx = sum(xs) / n
    mz = sum(zs) / n
    num = sum((xs[i]-mx)*(zs[i]-mz) for i in range(n))
    den = sum((xs[i]-mx)**2 for i in range(n))
    slope = (num/den) if abs(den) > 1e-30 else 0.0
    inter = mz - slope*mx
    return [{"x": xs[i], "y": p["y"], "z": zs[i] - (slope*xs[i] + inter)} for i, p in enumerate(pts)]

def write_dxf(pts, out_path, zh=None, center=False):
    """Schreibt ein valides ASCII-DXF (R2000) MIT ezdxf. ezdxf ist erforderlich
    (Hand-Version entfernt, da ODA/Inventor strengere Syntax fordert als ezdxf).
    x3p-Achsen (Meter) -> mm. Z mit --zh skaliert (default 1000).
    center=True: verschiebt Profil auf X ab 0 und Z um Mittelwert zentriert
    (damit es in CAD ohne Zoom-Suche sichtbar ist)."""
    import ezdxf
    if zh is None:
        zh = 1000.0
    pts_sorted = sorted(pts, key=lambda q: q["x"])
    zf = 1.0 if zh == 0 else zh
    if center:
        x0 = pts_sorted[0]["x"]
        zmean = sum(p["z"] for p in pts_sorted) / len(pts_sorted)
        points = [((p["x"]-x0)*1000.0, (p["z"]-zmean)*1000.0*zf) for p in pts_sorted]
    else:
        points = [(p["x"]*1000.0, p["z"]*1000.0*zf) for p in pts_sorted]
    doc = ezdxf.new("R2000", setup=True)
    doc.units = ezdxf.units.MM
    doc.layers.add("PROFIL", color=7)
    doc.modelspace().add_lwpolyline(points, dxfattribs={"layer": "PROFIL"})
    doc.saveas(out_path)
    return out_path

def main():
    argv = sys.argv[1:]
    if not argv:
        log("Nutzung: python3 x3p_convert.py datei1.x3p [datei2.x3p ...] [--dxf [out.dxf]] [--csv [out.csv]] [--x3p [out.x3p]] [--xz [out.txt]] [--zh Z] [--center] [--detrend] [--plt]")
        log("Stapelverarbeitung: mehrere .x3p nacheinander; ohne expliziten Ausgabepfad")
        log("erhaelt jede Ausgabe den Namen der jeweiligen x3p (a.x3p -> a.dxf).")
        sys.exit(2)

    # Argumente parsen: Eingabedateien = Token ohne "--"; Optionswerte rauben den
    # naechsten Token nur, wenn er nicht mit "--" beginnt (daher optional).
    # ovals enthaelt NUR gesetzte Ausgabe-Flags; Wert None bedeutet "Name aus x3p ableiten".
    ovals = {}
    bools = set()
    inputs = []
    i = 0
    while i < len(argv):
        t = argv[i]
        if t in ("--csv", "--x3p", "--xz", "--dxf", "--zh"):
            if i + 1 < len(argv) and not argv[i+1].startswith("--"):
                ovals[t] = argv[i+1]
                i += 2
            else:
                ovals[t] = None
                i += 1
        elif t in ("--center", "--detrend", "--plt"):
            bools.add(t); i += 1
        elif t.startswith("--"):
            log("Unbekannte Option:", t); sys.exit(2)
        else:
            inputs.append(t); i += 1

    if not inputs:
        log("Keine .x3p-Datei(en) angegeben.")
        sys.exit(2)
    multi = len(inputs) > 1
    pxh  = float(ovals["--zh"]) if "--zh" in ovals and ovals["--zh"] is not None else None
    pcen = "--center" in bools
    pdtr = "--detrend" in bools
    do_plt = "--plt" in bools

    def out_path(cfg_val, path, ext):
        """Expliziter Pfad (nur Einzeldatei) ODER Namensableitung von der x3p.
        Abgeleiteter Name nie gleich der Eingabedatei -> sonst wuerde z.B. ein
        re-serialisiertes --x3p die Quelle ueberschreiben."""
        if cfg_val is not None and not multi:
            return cfg_val
        if cfg_val is not None and multi:
            log("Hinweis: expliziter Ausgabepfad '%s' wird fuer die Stapel-" % cfg_val,
                "verarbeitung ignoriert; Name wird pro Datei abgeleitet.")
        base, pext = os.path.splitext(path)
        out = base + "." + ext
        if os.path.normcase(os.path.abspath(out)) == os.path.normcase(os.path.abspath(path)):
            return base + "_incremental." + ext
        return out

    def process(path):
        with open(path, "rb") as f:
            raw = f.read()
        x = X3P(raw)
        log("Feature:", x.feature, "| Matrix:", x.size_x, x.size_y, x.size_z)
        log("CX:", x.CX, "CY:", x.CY, "CZ:", x.CZ)
        pts = x.read_matrix()
        # NaN-Punkte (ungültige Kontakt-/Tastpunkte) entfernen
        before = len(pts)
        pts = [p for p in pts if all(_isfinite(v) for v in (p["x"], p["y"], p["z"]))]
        if len(pts) != before:
            log("NaN-Punkte entfernt:", before - len(pts))
        n = len(pts)
        if n == 0:
            log("Keine Punkte gelesen (Datei %s)." % path); return
        xs = [p["x"] for p in pts]; zs = [p["z"] for p in pts]
        log("Punkte:", n, "| X-Bereich:", min(xs), "..", max(xs),
            "| Z-Bereich:", min(zs), "..", max(zs))

        if "--csv" in ovals:
            out_csv = out_path(ovals["--csv"], path, "csv")
            if out_csv:
                with open(out_csv, "w", newline="") as fh:
                    fh.write("x,y,z\n")
                    for p in pts:
                        fh.write("%.10g,%.10g,%.10g\n" % (p["x"], p["y"], p["z"]))
                log("CSV geschrieben:", out_csv)

        if do_plt:
            plot_ascii(xs, zs, width=80, height=24)

        if "--x3p" in ovals:
            out_x3p = out_path(ovals["--x3p"], path, "x3p")
            if out_x3p:
                x.as_incremental_x3p(pts, out_x3p)
                log("Incremental-x3p geschrieben:", out_x3p)

        # MountainsMap-ASCII: Zwei-Spalten X + Z, strikt fuer Profil-Import
        if "--xz" in ovals:
            pz = out_path(ovals["--xz"], path, "xz")
            if pz:
                with open(pz, "w", newline="") as fh:
                    fh.write("# x z\n")
                    for p in sorted(pts, key=lambda q: q["x"]):
                        fh.write("%.10g %.10g\n" % (p["x"], p["z"]))
                log("XZ-Datei (Mountains-Profil-Import) geschrieben:", pz)

        # DXF-Export (via ezdxf, valide fuer ODA/Inventor)
        if "--dxf" in ovals:
            pdxf = out_path(ovals["--dxf"], path, "dxf")
            if pdxf:
                pts_out = _detrend(pts) if pdtr else pts
                write_dxf(pts_out, pdxf, zh=pxh, center=pcen)
                log("DXF geschrieben:", pdxf, "(center=%s, detrend=%s)" % (pcen, pdtr))

    for idx, path in enumerate(inputs):
        if multi:
            log("== Datei %d/%d: %s ==" % (idx + 1, len(inputs), path))
        try:
            process(path)
        except Exception as e:
            log("FEHLER bei", path, ":", type(e).__name__, "-", e)
            continue

def plot_ascii(xs, zs, width=78, height=20):
    if not xs: return
    zmin, zmax = min(zs), max(zs)
    if zmax - zmin < 1e-12: zmax = zmin + 1
    n = len(xs)
    cols = min(width, n)
    rows = height
    grid = [[" "]*cols for _ in range(rows)]
    # downsample
    idxs = [int(i*(n-1)/(cols-1)) for i in range(cols)]
    for c, i in enumerate(idxs):
        r = int((zs[i]-zmin)/(zmax-zmin)*(rows-1))
        r = max(0, min(rows-1, rows-1-r))
        grid[r][c] = "#"
    for row in grid:
        print("".join(row))
    print("Z: %.6g .. %.6g (unterste Zeile=min)" % (zmin, zmax))

if __name__ == "__main__":
    main()