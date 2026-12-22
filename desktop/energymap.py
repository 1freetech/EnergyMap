"""EnergyMap Python desktop edition. Read-only global atlas in the BitcoinVersus.tech style.

The reviewed repository datasets are bundled unchanged. Capacity (MW) is not
energy generation (MWh); proposed data-center loads are not operating plants.
"""
from __future__ import annotations

import json
import math
import os
import tempfile
import sys
import urllib.request
import zipfile
import tkinter as tk
import webbrowser
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from uuid import uuid4

# Native map renderer is included here so a single-script launch from a Windows ZIP
# preview cannot fail because desktop/atlas_view.py was not extracted.
MAP_MODES = ("United States", "World globe")

# BitcoinVersus.tech house style (from the live site's theme presets):
# base #060b05, contrast #36fa07, primary #4bfa00, monospace
# "Anonymous Pro" / "Courier Prime". Tk falls back to an installed
# monospace face when those fonts are not present.
BV_BG = "#060b05"
BV_PANEL = "#0b1509"
BV_GREEN = "#36fa07"
BV_PRIMARY = "#4bfa00"
BV_DIM = "#1f6e0c"
BV_FAINT = "#123d08"
BV_AMBER = "#ffb000"
BV_SELECTED = "#eaff6b"
# Map dot colors by project type. Filled dots are recorded site coordinates;
# hollow dots are approximate town/locality references.
MARKER_CLASSES = (
    ("Bitcoin mining", "#f7931a"),
    ("AI / data center", "#00d9ff"),
    ("Nuclear power", "#c77dff"),
    ("Fossil power", "#ffd23f"),
    ("Renewable & storage", "#36fa07"),
    ("Other power", "#e6e6e6"),
)
MARKER_COLORS = dict(MARKER_CLASSES)


def marker_class(record):
    """Project type used for dot color and the table's Type column."""
    kind = record.get("recordType") or "Power generation"
    if kind == "Bitcoin mining":
        return "Bitcoin mining"
    if kind == "Data centers / campuses":
        return "AI / data center"
    tech = str(record.get("energyType") or "").casefold()
    if "nuclear" in tech or "fusion" in tech:
        return "Nuclear power"
    if "biomass" not in tech and any(word in tech for word in ("gas", "coal", "oil", "petroleum", "lignite", "diesel")):
        return "Fossil power"
    if any(word in tech for word in ("hydro", "solar", "wind", "geotherm", "biomass",
                                     "pumped", "storage", "battery", "renewable", "wave", "tidal", "waste-to-energy")):
        return "Renewable & storage"
    return "Other power"


BV_FONT_CANDIDATES = ("Anonymous Pro", "Courier Prime", "Consolas", "Menlo",
                      "DejaVu Sans Mono", "Liberation Mono", "Courier New", "Courier")
BV_FONT = "Courier"


def pick_font(root, candidates=BV_FONT_CANDIDATES):
    """First installed monospace face from the site's font stack."""
    try:
        from tkinter import font as tkfont
        installed = {name.casefold(): name for name in tkfont.families(root)}
    except tk.TclError:
        return candidates[-1]
    for name in candidates:
        if name.casefold() in installed:
            return installed[name.casefold()]
    return candidates[-1]


def apply_bitcoinversus_theme(root):
    """Dark terminal-green ttk theme matching bitcoinversus.tech."""
    global BV_FONT
    BV_FONT = pick_font(root)
    body, bold = (BV_FONT, 10), (BV_FONT, 10, "bold")
    root.configure(bg=BV_BG)
    style = ttk.Style(root)
    try:
        style.theme_use("clam")
    except tk.TclError:
        pass
    style.configure(".", background=BV_BG, foreground=BV_GREEN, fieldbackground=BV_BG,
                    font=body, bordercolor=BV_DIM, lightcolor=BV_BG, darkcolor=BV_BG,
                    troughcolor=BV_PANEL, selectbackground=BV_GREEN,
                    selectforeground=BV_BG, insertcolor=BV_GREEN, focuscolor=BV_GREEN)
    style.configure("TFrame", background=BV_BG)
    style.configure("TLabel", background=BV_BG, foreground=BV_GREEN, font=body)
    style.configure("Heading.TLabel", foreground=BV_PRIMARY, font=(BV_FONT, 10, "bold"))
    style.configure("TButton", background=BV_GREEN, foreground=BV_BG, font=bold,
                    borderwidth=0, padding=(10, 3), relief="flat")
    style.map("TButton", background=[("pressed", BV_DIM), ("active", BV_PRIMARY)],
              foreground=[("disabled", BV_DIM)])
    style.configure("TEntry", fieldbackground=BV_BG, foreground=BV_GREEN,
                    insertcolor=BV_GREEN, bordercolor=BV_DIM)
    style.configure("TCombobox", fieldbackground=BV_BG, background=BV_PANEL,
                    foreground=BV_GREEN, arrowcolor=BV_GREEN, bordercolor=BV_DIM)
    style.map("TCombobox", fieldbackground=[("readonly", BV_BG)],
              foreground=[("readonly", BV_GREEN)], selectbackground=[("readonly", BV_BG)],
              selectforeground=[("readonly", BV_PRIMARY)])
    root.option_add("*TCombobox*Listbox.background", BV_BG)
    root.option_add("*TCombobox*Listbox.foreground", BV_GREEN)
    root.option_add("*TCombobox*Listbox.selectBackground", BV_GREEN)
    root.option_add("*TCombobox*Listbox.selectForeground", BV_BG)
    root.option_add("*TCombobox*Listbox.font", body)
    style.configure("Treeview", background=BV_BG, fieldbackground=BV_BG,
                    foreground=BV_GREEN, rowheight=22, font=body, bordercolor=BV_DIM)
    style.map("Treeview", background=[("selected", BV_GREEN)],
              foreground=[("selected", BV_BG)])
    style.configure("Treeview.Heading", background=BV_GREEN, foreground=BV_BG,
                    font=bold, relief="flat", bordercolor=BV_BG)
    style.map("Treeview.Heading", background=[("active", BV_PRIMARY)])
    for orient in ("Vertical", "Horizontal"):
        style.configure(f"{orient}.TScrollbar", background=BV_FAINT, troughcolor=BV_BG,
                        arrowcolor=BV_GREEN, bordercolor=BV_BG)
        style.map(f"{orient}.TScrollbar", background=[("active", BV_DIM)])
    style.configure("TPanedwindow", background=BV_FAINT)
    style.configure("Sash", sashthickness=5, gripcount=0, background=BV_FAINT)
    return BV_FONT


def rings_from_features(geojson):
    """Yield (name, ring) for polygon exteriors; coordinates remain lon, lat."""
    for feature in geojson.get("features", []):
        geometry = feature.get("geometry") or {}
        kind = geometry.get("type")
        if kind == "Polygon":
            polygons = [geometry.get("coordinates", [])]
        elif kind == "MultiPolygon":
            polygons = geometry.get("coordinates", [])
        else:
            continue
        for polygon in polygons:
            if polygon and len(polygon[0]) >= 3:
                yield feature.get("name", ""), polygon[0]


def project_orthographic(lon, lat, center_lon, center_lat=20.0):
    """Orthographic unit-disk coordinates and positive visible-hemisphere depth."""
    a, b = math.radians(lat), math.radians(center_lat)
    delta = math.radians((lon - center_lon + 180) % 360 - 180)
    ca, sa, cb, sb = math.cos(a), math.sin(a), math.cos(b), math.sin(b)
    return (ca * math.sin(delta), cb * sa - sb * ca * math.cos(delta),
            sb * sa + cb * ca * math.cos(delta))


def _horizon(a, b):
    """Interpolate a boundary crossing onto the orthographic circle."""
    t = a[2] / (a[2] - b[2])
    x = a[0] + t * (b[0] - a[0])
    y = a[1] + t * (b[1] - a[1])
    size = math.hypot(x, y)
    return (x / size, y / size) if size else (0.0, 1.0)


def clip_hemisphere(ring, center_lon, center_lat=20.0):
    """Clip geographic polygons at the visible hemisphere (z >= 0).

    Returns unit-disk x/y positions. Backside geographic points never appear.
    """
    if len(ring) < 3:
        return []
    vertices = [project_orthographic(lon, lat, center_lon, center_lat)
                for lon, lat in ring]
    clipped = []
    prev = vertices[-1]
    for curr in vertices:
        inside_prev, inside_curr = prev[2] >= 0, curr[2] >= 0
        if inside_curr:
            if not inside_prev:
                clipped.append(_horizon(prev, curr))
            clipped.append((curr[0], curr[1]))
        elif inside_prev:
            clipped.append(_horizon(prev, curr))
        prev = curr
    return clipped if len(clipped) >= 3 else []


class AtlasMap(ttk.Frame):
    """Data viewer map: real polygons, plot point selection, and rotating globe."""

    def __init__(self, parent, states, countries, on_select):
        super().__init__(parent)
        self.states = tuple(rings_from_features(states))
        self.countries = tuple(rings_from_features(countries))
        self.on_select = on_select
        self.visible = {}
        self.selected = None
        self.focus_state = ""
        self.point_hits = []
        self._locality_stack = {}
        self.globe_lon = -100.0
        self.spin_id = None
        self.drag_from = None
        self.drag_moved = False
        self.mode = tk.StringVar(value=MAP_MODES[0])
        self.note = tk.StringVar(value="Real boundaries • Approximate source coordinates")
        controls = ttk.Frame(self)
        controls.pack(fill="x", pady=(2, 5))
        ttk.Label(controls, text="> GEOGRAPHIC ATLAS", style="Heading.TLabel").pack(
            anchor="w", padx=2
        )
        # Keep the atlas tools on their own line so the right pane does not
        # demand 600+ pixels and squeeze the projects table out of view.
        toolbar = ttk.Frame(controls)
        toolbar.pack(fill="x", pady=(4, 0))
        self.map_combo = ttk.Combobox(toolbar, textvariable=self.mode, values=MAP_MODES,
                                      state="readonly", width=13)
        self.map_combo.pack(side="left", padx=(2, 4))
        self.map_combo.bind("<<ComboboxSelected>>", self.change_mode)
        self.spin_button = ttk.Button(toolbar, text="Spin globe", command=self.toggle_spin, width=11)
        self.spin_button.pack(side="left", padx=(0, 4))
        ttk.Button(toolbar, text="Reset", command=self.reset_map, width=6).pack(side="left")
        self.canvas = tk.Canvas(self, bg=BV_BG, highlightthickness=1,
                                highlightbackground=BV_DIM, height=400)
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<Configure>", self._on_map_resize)
        self.canvas.bind("<ButtonPress-1>", self.mouse_down)
        self.canvas.bind("<B1-Motion>", self.mouse_drag)
        self.canvas.bind("<ButtonRelease-1>", self.mouse_up)
        self.caption = ttk.Label(self, textvariable=self.note, padding=(3, 5), wraplength=270)
        self.caption.pack(fill="x")
        self._sync_spin_state()

    def _on_map_resize(self, event):
        self.caption.configure(wraplength=max(170, event.width - 12))
        self.draw()

    def _sync_spin_state(self):
        if self.mode.get() != "World globe":
            self.spin_button.configure(state="disabled", text="Spin globe")
        else:
            self.spin_button.configure(state="normal", text="Stop spinning" if self.spin_id else "Spin globe")

    def set_records(self, visible, selected=None, focus_state=""):
        self.visible = visible
        self.selected = selected
        self.focus_state = focus_state
        self.draw()

    def change_mode(self, _event=None):
        if self.mode.get() != "World globe":
            self.stop_spin()
        self._sync_spin_state()
        self.draw()

    def reset_map(self):
        self.stop_spin()
        self.globe_lon = -100.0
        self.draw()

    def toggle_spin(self):
        if self.spin_id is not None:
            self.stop_spin()
        elif self.mode.get() == "World globe":
            self.spin_id = self.after(100, self._spin)
            self._sync_spin_state()

    def _spin(self):
        self.spin_id = None
        if self.mode.get() != "World globe" or not self.winfo_exists():
            return
        self.globe_lon = (self.globe_lon + 5 + 180) % 360 - 180
        self.draw()
        self.spin_id = self.after(100, self._spin)

    def stop_spin(self):
        if self.spin_id is not None:
            self.after_cancel(self.spin_id)
            self.spin_id = None
        self._sync_spin_state()

    def destroy(self):
        self.stop_spin()
        super().destroy()

    def mouse_down(self, event):
        self.drag_from = (event.x, event.y)
        self.drag_moved = False

    def mouse_drag(self, event):
        if not self.drag_from or self.mode.get() != "World globe":
            return
        dx = event.x - self.drag_from[0]
        if abs(dx) > 2:
            self.drag_moved = True
            self.stop_spin()
            self.globe_lon = (self.globe_lon - dx * .55 + 180) % 360 - 180
            self.drag_from = (event.x, event.y)
            self.draw()

    def mouse_up(self, event):
        if not self.drag_moved and self.point_hits:
            nearest = min(self.point_hits, key=lambda item: (item[0]-event.x)**2 + (item[1]-event.y)**2)
            if (nearest[0]-event.x)**2 + (nearest[1]-event.y)**2 < 15**2:
                self.on_select(nearest[2])
        self.drag_from = None
        self.drag_moved = False

    @staticmethod
    def _position(lon, lat, bounds, screen):
        x0, y0, x1, y1 = screen
        l0, a0, l1, a1 = bounds
        return x0 + (lon - l0) / (l1 - l0) * (x1 - x0), y1 - (lat - a0) / (a1 - a0) * (y1 - y0)

    @staticmethod
    def _viewport(w, h):
        """Keep a predictable USA map aspect ratio when panes are resized."""
        margin = 24
        available_w = max(80, w - 2 * margin)
        available_h = max(80, h - 92)
        aspect = 1.85
        width = min(available_w, available_h * aspect)
        height = width / aspect
        x0 = (w - width) / 2
        y0 = max(12, (available_h - height) / 2 + 10)
        return (x0, y0, x0 + width, y0 + height)


    def draw(self):
        c = self.canvas
        c.delete("all")
        w = max(300, c.winfo_width())
        h = max(230, c.winfo_height())
        self.point_hits = []
        self._locality_stack = {}
        if self.mode.get() == "World globe":
            self._draw_globe(c, w, h)
        else:
            self._draw_united_states(c, w, h)
        self._draw_legend(c, w)
        locations = sum(1 for r in self.visible.values() if self._coordinates(r))
        approximate = sum(1 for r in self.visible.values()
                          if self._coordinates(r) and r.get("markerKind") == "locality")
        missing = len(self.visible) - locations
        self.note.set(
            f"{locations} location dots ({approximate} approximate town references)  •  "
            f"{missing} unlocated (list only; no invented dots)  •  "
            "All map site markers are circles"
        )

    def _draw_legend(self, c, w):
        """Color key for project types present in the current list (circles only)."""
        present = {marker_class(r) for r in self.visible.values()}
        rows = [(name, color) for name, color in MARKER_CLASSES if name in present]
        if not rows:
            return
        x, y = w - 150, 30
        for name, color in rows:
            c.create_oval(x, y - 4, x + 8, y + 4, fill=color, outline=color, tags=("legend",))
            c.create_text(x + 13, y, text=name, anchor="w", fill=color,
                          font=(BV_FONT, 8), tags=("legend",))
            y += 15
        c.create_oval(x, y - 4, x + 8, y + 4, fill=BV_GREEN, outline=BV_BG, tags=("legend",))
        c.create_text(x + 13, y, text="filled = recorded site", anchor="w", fill=BV_DIM,
                      font=(BV_FONT, 8), tags=("legend",))
        y += 13
        c.create_oval(x, y - 4, x + 8, y + 4, fill=BV_BG, outline=BV_GREEN, width=2,
                      tags=("legend",))
        c.create_text(x + 13, y, text="hollow = approx. town", anchor="w", fill=BV_DIM,
                      font=(BV_FONT, 8), tags=("legend",))

    def _draw_united_states(self, c, w, h):
        bounds = (-125.0, 24.0, -66.0, 50.0)
        screen = self._viewport(w, h)
        c.create_rectangle(0, 0, w, h, fill=BV_BG, outline="")
        for state, ring in self.states:
            if state in ("Alaska", "Hawaii"):
                continue
            coords = []
            for lon, lat in ring:
                if -127 <= lon <= -64 and 22 <= lat <= 52:
                    coords.extend(self._position(lon, lat, bounds, screen))
            if len(coords) >= 6:
                chosen = state == self.focus_state
                c.create_polygon(coords, fill=BV_FAINT if not chosen else BV_DIM,
                                 outline=BV_DIM if not chosen else BV_PRIMARY, width=1)
        # Alaska and Hawaii are real geographic polygons displayed as standard insets.
        inset_y = h - 69
        alaska_box = (max(18, screen[0]), inset_y, max(18, screen[0]) + 112, h - 10)
        hawaii_box = (alaska_box[2] + 10, inset_y, alaska_box[2] + 88, h - 10)
        for name, box, inset_bounds in (("Alaska", alaska_box, (-179, 50, -129, 72)),
                                       ("Hawaii", hawaii_box, (-161.5, 18, -154, 23))):
            c.create_rectangle(*box, fill=BV_PANEL, outline=BV_DIM, width=1)
            for state, ring in self.states:
                if state != name:
                    continue
                pieces = []
                for lon, lat in ring:
                    if inset_bounds[0] <= lon <= inset_bounds[2] and inset_bounds[1] <= lat <= inset_bounds[3]:
                        pieces.extend(self._position(lon, lat, inset_bounds, box))
                if len(pieces) >= 6:
                    c.create_polygon(pieces, fill=BV_FAINT if self.focus_state != name else BV_DIM,
                                     outline=BV_DIM)
            c.create_text(box[0] + 5, box[1] + 7, text=name[:2].upper(), anchor="w",
                          fill=BV_GREEN, font=(BV_FONT, 8, "bold"))
        for key, row in self.visible.items():
            loc = self._coordinates(row)
            if loc is None:
                continue
            lon, lat = loc
            if bounds[0] <= lon <= bounds[2] and bounds[1] <= lat <= bounds[3]:
                x, y = self._position(lon, lat, bounds, screen)
            elif -179 <= lon <= -129 and 50 <= lat <= 72:
                x, y = self._position(lon, lat, (-179, 50, -129, 72), alaska_box)
            elif -161.5 <= lon <= -154 and 18 <= lat <= 23:
                x, y = self._position(lon, lat, (-161.5, 18, -154, 23), hawaii_box)
            else:
                continue
            self._pin(c, x, y, key)
        c.create_text(w - 10, h - 13, text="Source: PublicaMundi U.S. state outlines",
                      anchor="e", fill=BV_DIM, font=(BV_FONT, 8))

    @staticmethod
    def _coordinates(row):
        try:
            lon, lat = float(row["lon"]), float(row["lat"])
            if math.isfinite(lon) and math.isfinite(lat) and -180 <= lon <= 180 and -90 <= lat <= 90:
                return lon, lat
        except (KeyError, TypeError, ValueError):
            pass
        return None

    def _pin(self, c, x, y, key):
        selected = key == self.selected
        approximate = self.visible[key].get("markerKind") == "locality"
        if approximate:
            # Spread collocated town-reference symbols only in screen pixels,
            # not by changing recorded lat/lon or promising exact site position.
            anchor = (round(x / 7), round(y / 7))
            occurrence = self._locality_stack.get(anchor, 0)
            self._locality_stack[anchor] = occurrence + 1
            if occurrence:
                theta = math.radians(occurrence * 137.5)
                radius = min(14, 7 + occurrence * 2)
                x += math.cos(theta) * radius
                y += math.sin(theta) * radius
        r = 6.5 if selected else 4.3
        color = MARKER_COLORS[marker_class(self.visible[key])]
        fill = BV_SELECTED if selected else BV_BG if approximate else color
        outline = color if approximate else BV_BG
        c.create_oval(x-r, y-r, x+r, y+r, fill=fill, outline=outline,
                      width=2.1 if approximate or selected else 1, tags=("pin",))
        self.point_hits.append((x, y, key))

    def _draw_globe(self, c, w, h):
        c.create_rectangle(0, 0, w, h, fill=BV_BG, outline="")
        radius = max(50, min((w - 55) / 2, (h - 38) / 2))
        cx, cy = w / 2, h / 2
        c.create_oval(cx-radius, cy-radius, cx+radius, cy+radius,
                      fill="#04140a", outline=BV_DIM, width=2)
        def to_canvas(x, y):
            return cx + radius * x, cy - radius * y
        # Physical meridians and parallels, drawn only on the visible hemisphere.
        for lat in (-60, -30, 0, 30, 60):
            self._draw_grid_line(c, [(lon, lat) for lon in range(-180, 181, 3)], to_canvas)
        for lon in range(-180, 180, 30):
            self._draw_grid_line(c, [(lon, lat) for lat in range(-90, 91, 3)], to_canvas)
        for _name, ring in self.countries:
            points = clip_hemisphere(ring, self.globe_lon)
            if len(points) >= 3:
                coords = []
                for x, y in points:
                    coords.extend(to_canvas(x, y))
                c.create_polygon(coords, fill=BV_FAINT, outline=BV_DIM, width=.7)
        # Redraw the globe edge to hide any boundary strokes outside the circle.
        c.create_oval(cx-radius, cy-radius, cx+radius, cy+radius, outline=BV_GREEN, width=2)
        for key, row in self.visible.items():
            loc = self._coordinates(row)
            if loc is None:
                continue
            px, py, z = project_orthographic(loc[0], loc[1], self.globe_lon)
            if z >= 0:
                x, y = to_canvas(px, py)
                self._pin(c, x, y, key)
        c.create_text(10, 12, text=f"GLOBE • {self.globe_lon:+.0f}° longitude",
                      fill=BV_GREEN, anchor="w", font=(BV_FONT, 9, "bold"))
        c.create_text(w-10, h-13, text="Natural Earth 1:110m • public domain",
                      anchor="e", fill=BV_DIM, font=(BV_FONT, 8))

    def _draw_grid_line(self, c, geographic_points, to_canvas):
        part = []
        for lon, lat in geographic_points:
            x, y, z = project_orthographic(lon, lat, self.globe_lon)
            if z >= 0:
                part.extend(to_canvas(x, y))
            else:
                if len(part) >= 4:
                    c.create_line(part, fill="#0e3108", width=1)
                part = []
        if len(part) >= 4:
            c.create_line(part, fill="#0e3108", width=1)


DATA_FILES = [f"data/states-{i:02d}.json" for i in range(1, 7)]
DATA_FILES.append("data/states-07-national.json")
OPERATING = "data/operating-1gw.json"
US_VIEWS = ("All sites", "All ≥1 GW", "Power plants", "EIA plants (2024)", "Curated plants", "Data centers", "Data centers ≥1 GW", "State rankings", "National top 25")
GLOBAL_VIEWS = ("Global — all sites", "Global ≥1 GW", "World power plants",
                "World reported projects", "Bitcoin mining — all sites", "Bitcoin mining ≥100 MW",
                "Country rankings")
VIEWS = (*GLOBAL_VIEWS, *US_VIEWS)
CATEGORY_FILTERS = ("All categories", "Power generation", "Energy storage", "Grid & transmission", "Fuel & heat", "Emerging energy", "Data centers / campuses", "Bitcoin mining")
ALL_TECHNOLOGIES = "All energy sources"
ALL_STATES = "All states"
ALL_COUNTRIES = "All countries"
US_COUNTRY = "United States"
FIELDS = ("name", "state", "energyType", "status", "lat", "lon",
          "capacityMW", "capacityBasis", "productionMW", "energyMWh",
          "energyPeriod", "article", "brief")


# EnergyMap works from a complete checkout, a standalone EXE, an adjacent
# data/ folder, or a complete GitHub repository ZIP. No working-directory guess
# is used until the complete eight-file dataset has been verified.
DATA_PATHS = (*DATA_FILES, OPERATING)
EIA_PATHS = tuple(f"data/eia2024-1gw-{i:02d}.json" for i in range(1, 8))
PROJECT_LOCALITY_PATHS = tuple(f"data/project-localities-{i:02d}.json" for i in range(1, 8))
# World layer: general-knowledge ≥1 GW plants outside the U.S. (three regional
# parts) plus worldwide projects reported by BitcoinVersus.tech.
WORLD_PLANT_PATHS = tuple(f"data/world-1gw-{i:02d}.json" for i in range(1, 4))
WORLD_PROJECT_PATH = "data/world-reported-projects.json"
WORLD_PATHS = (*WORLD_PLANT_PATHS, WORLD_PROJECT_PATH)
# Every Bitcoin mining site reported on BitcoinVersus.tech (any size).
MINING_PATH = "data/bitcoin-mining-sites.json"
MINING_LARGE_MW = 100
BTC_ORANGE = "#f7931a"
# EIA plant identities confirmed against the 23 curated existing records.
# Suppress duplicates ONLY in the combined view; keep sources separate.
CURATED_EIA_CODES = frozenset({
    "6163", "649", "6008", "46", "3399", "6145", "6152", "7722",
    "6146", "3082", "3921", "55480", "6051", "3895", "6180", "55091",
    "3407", "153", "371", "1379", "55097", "55215",
})
EIA_TECHNOLOGY = {
    "gas": "Natural gas", "coal": "Coal", "nuclear": "Nuclear",
    "hydro": "Hydroelectric", "wind": "Wind", "solar_utility": "Solar",
    "pumped_storage": "Pumped storage", "geothermal": "Geothermal",
    "biomass": "Biomass", "petroleum": "Petroleum", "other": "Other",
}
DATA_ZIP_URL = "https://github.com/1freetech/EnergyMap/archive/refs/heads/main.zip"
MAX_DATA_ZIP_BYTES = 12 * 1024 * 1024
MAX_JSON_BYTES = 5 * 1024 * 1024


def _data_store():
    return Path.home() / ".energymap"


def _candidate_sources():
    """Yield likely complete dataset locations, in precedence order."""
    if getattr(sys, "_MEIPASS", None):
        yield Path(sys._MEIPASS)
    script = Path(__file__).resolve()
    yield script.parent.parent              # normal desktop/energymap.py
    yield script.parent                     # copied energymap.py + data/
    yield Path(sys.executable).resolve().parent  # adjacent to native executable
    selected = _data_store() / "data-source.txt"
    if selected.is_file():
        try:
            yield Path(selected.read_text(encoding="utf-8").strip())
        except OSError:
            pass
    yield _data_store() / "EnergyMap-data.zip"  # first-launch download
    yield Path.cwd()                      # running from a complete checkout


def _zip_entries(archive):
    """Map all eight expected files without extracting any ZIP entries."""
    names = set(archive.namelist())
    suffix = DATA_FILES[0]
    prefixes = sorted({name[:-len(suffix)] for name in names
                       if name.endswith("/" + suffix) or name == suffix})
    for prefix in prefixes:
        if all(prefix + relative in names for relative in DATA_PATHS):
            return {relative: prefix + relative for relative in DATA_PATHS}
    raise FileNotFoundError("ZIP must contain all eight data/*.json files from EnergyMap.")


def _load_source(source):
    if source.is_file() and source.suffix.lower() == ".zip":
        with zipfile.ZipFile(source) as archive:
            entries = _zip_entries(archive)
            def read(relative):
                info = archive.getinfo(entries[relative])
                if info.file_size > MAX_JSON_BYTES:
                    raise ValueError(f"Data file too large: {relative}")
                return json.loads(archive.read(info).decode("utf-8-sig"))
            return _records_from_reader(read)
    base = source.parent if source.name.lower() == "data" else source
    if not all((base / relative).is_file() for relative in DATA_PATHS):
        raise FileNotFoundError(f"Missing EnergyMap JSON files under {base / 'data'}")
    def read(relative):
        path = base / relative
        if path.stat().st_size > MAX_JSON_BYTES:
            raise ValueError(f"Data file too large: {relative}")
        return json.loads(path.read_text(encoding="utf-8-sig"))
    return _records_from_reader(read)


def _records_from_reader(read):
    rankings = []
    for relative in DATA_FILES:
        value = read(relative)
        if not isinstance(value, list):
            raise ValueError(f"{relative} must contain a JSON array")
        rankings.extend(value)
    operating = read(OPERATING)
    if not isinstance(operating, list):
        raise ValueError(f"{OPERATING} must contain a JSON array")
    return rankings, operating


def load_data(source=None):
    """Only accept a complete local dataset; never fabricate missing records."""
    if source is not None:
        return _load_source(Path(source).expanduser())
    seen = set()
    for candidate in _candidate_sources():
        candidate = candidate.expanduser()
        if candidate in seen:
            continue
        seen.add(candidate)
        if ((candidate.is_file() and candidate.suffix.lower() == ".zip")
                or candidate.is_dir()):
            try:
                return _load_source(candidate)
            except FileNotFoundError:
                continue  # partial/copy-only folders are not authoritative
    raise FileNotFoundError(
        "The eight EnergyMap data/*.json files are missing from this installation. "
        "Choose a complete EnergyMap repository folder/ZIP or download the data once."
    )


def download_repo_data():
    """Download the public GitHub ZIP only after explicit user consent."""
    store = _data_store()
    store.mkdir(parents=True, exist_ok=True)
    final = store / "EnergyMap-data.zip"
    pending = store / "EnergyMap-data.zip.tmp"
    try:
        req = urllib.request.Request(DATA_ZIP_URL, headers={"User-Agent": "EnergyMap-Desktop"})
        with urllib.request.urlopen(req, timeout=30) as response, pending.open("wb") as out:
            size = 0
            while True:
                chunk = response.read(65536)
                if not chunk:
                    break
                size += len(chunk)
                if size > MAX_DATA_ZIP_BYTES:
                    raise ValueError("Download exceeded 12 MB; stopped for safety")
                out.write(chunk)
        with zipfile.ZipFile(pending) as archive:
            entries = _zip_entries(archive)
            def read(relative):
                info = archive.getinfo(entries[relative])
                if info.file_size > MAX_JSON_BYTES:
                    raise ValueError(f"Data file too large: {relative}")
                return json.loads(archive.read(info).decode("utf-8-sig"))
            _records_from_reader(read)
        load_geo_data(pending)
        load_eia_catalog(pending)
        load_project_localities(pending)
        load_world_catalog(pending)
        load_mining_sites(pending)
    except Exception:
        pending.unlink(missing_ok=True)
        raise
    pending.replace(final)
    return final


def recover_data(error):
    """Guide standalone .py users to an existing dataset or a one-time download."""
    root = tk.Tk()
    root.withdraw()
    try:
        answer = messagebox.askyesnocancel(
            "EnergyMap data missing",
            f"{error}\n\nYES — download the public EnergyMap repository data "
            "from GitHub (requires internet; saved for offline use).\n\n"
            "NO — choose a complete extracted repository folder or ZIP on this PC.\n\n"
            "CANCEL — exit without changing files.", parent=root)
        if answer is None:
            return False
        if answer:
            try:
                source = download_repo_data()
                load_data(source)
                load_geo_data(source)
                load_eia_catalog(source)
                load_project_localities(source)
                load_world_catalog(source)
                load_mining_sites(source)
                return True
            except (OSError, ValueError, zipfile.BadZipFile, UnicodeError) as exc:
                messagebox.showerror("Download unsuccessful", str(exc), parent=root)
                return False
        choose_zip = messagebox.askyesno("Select data source",
                                        "Is your complete repository saved as a ZIP file?\n"
                                        "YES — select ZIP. NO — select the repository or data folder.", parent=root)
        if choose_zip:
            chosen = filedialog.askopenfilename(parent=root, title="Select EnergyMap repository ZIP",
                                                filetypes=[("ZIP files", "*.zip")])
        else:
            chosen = filedialog.askdirectory(parent=root, title="Select EnergyMap folder containing data")
        if not chosen:
            return False
        try:
            load_data(chosen)
            load_geo_data(chosen)
            load_eia_catalog(chosen)
            load_project_localities(chosen)
            load_world_catalog(chosen)
            load_mining_sites(chosen)
            _data_store().mkdir(parents=True, exist_ok=True)
            (_data_store() / "data-source.txt").write_text(chosen, encoding="utf-8")
            return True
        except (OSError, ValueError, zipfile.BadZipFile, UnicodeError) as exc:
            messagebox.showerror("Invalid data source", str(exc), parent=root)
            return False
    finally:
        root.destroy()



GEO_FILES = ("assets/us_states.geojson", "assets/world_countries.geojson")


def load_geo_data(source=None):
    """Read bundled real boundary coordinates; never invent a substitute basemap."""
    sources = [Path(source).expanduser()] if source is not None else list(_candidate_sources())
    for candidate in sources:
        candidate = Path(candidate).expanduser()
        if candidate.is_dir():
            root = candidate.parent if candidate.name.lower() == "assets" else candidate
            if all((root / x).is_file() for x in GEO_FILES):
                return tuple(json.loads((root / x).read_text(encoding="utf-8-sig"))
                             for x in GEO_FILES)
        elif candidate.is_file() and (candidate.suffix.lower() == ".zip" or zipfile.is_zipfile(candidate)):
            try:
                with zipfile.ZipFile(candidate) as archive:
                    names = set(archive.namelist())
                    first = GEO_FILES[0]
                    prefixes = [key[:-len(first)] for key in names if key.endswith(first)]
                    for prefix in prefixes:
                        if all(prefix + x in names for x in GEO_FILES):
                            return tuple(json.loads(archive.read(prefix + x).decode("utf-8-sig"))
                                         for x in GEO_FILES)
            except zipfile.BadZipFile:
                pass
    raise FileNotFoundError(
        "Geographic basemap files are missing. Download the new complete EnergyMap "
        "repository ZIP with its assets/ folder or choose a complete extracted checkout."
    )



def _validate_eia_catalog(parts):
    """Defensive validation of sourced, geocoded, 1 GW+ historical facilities."""
    rows, seen = [], set()
    for part in parts:
        if not isinstance(part, list):
            raise ValueError("EIA catalog part must be a JSON array")
        for source in part:
            if not isinstance(source, dict):
                raise ValueError("EIA catalog entries must be objects")
            entry = dict(source)
            code = str(entry.get("eiaPlantCode", ""))
            mw = entry.get("capacityMW")
            lat, lon = entry.get("lat"), entry.get("lon")
            mwh = entry.get("energyMWh")
            if not code.isdigit() or code in seen:
                raise ValueError("Duplicate/missing EIA plant code: " + code)
            if not (isinstance(mw, (int, float)) and math.isfinite(mw) and mw >= 1000):
                raise ValueError("Nonqualifying MW for EIA plant " + code)
            if not (isinstance(lat, (int, float)) and isinstance(lon, (int, float))
                    and math.isfinite(lat) and math.isfinite(lon)
                    and -90 <= lat <= 90 and -180 <= lon <= 180):
                raise ValueError("Invalid coordinates for EIA plant " + code)
            if not (isinstance(mwh, (int, float)) and math.isfinite(mwh) and mwh > 0):
                raise ValueError("Missing positive 2024 net generation for EIA plant " + code)
            if entry.get("sourcePeriod") != "2024-12":
                raise ValueError("Wrong EIA source vintage for plant " + code)
            if not isinstance(entry.get("name"), str) or not entry["name"].strip():
                raise ValueError("Missing EIA plant name for " + code)
            entry["energyType"] = EIA_TECHNOLOGY.get(entry.get("energyType"), "Other")
            seen.add(code)
            rows.append(entry)
    return sorted(rows, key=lambda x: (-x["capacityMW"], x["name"]))


def load_eia_catalog(source=None):
    """Load all 7 sourced EIA regional parts from checkout, ZIP, or frozen build.

    Missing/incomplete additions are fatal, not silently shown as an empty map.
    """
    sources = [Path(source).expanduser()] if source is not None else list(_candidate_sources())
    for candidate in sources:
        candidate = Path(candidate).expanduser()
        if candidate.is_dir():
            root = candidate.parent if candidate.name.lower() == "data" else candidate
            if all((root / rel).is_file() for rel in EIA_PATHS):
                return _validate_eia_catalog([
                    json.loads((root / rel).read_text(encoding="utf-8-sig"))
                    for rel in EIA_PATHS
                ])
        elif candidate.is_file() and (candidate.suffix.lower() == ".zip" or zipfile.is_zipfile(candidate)):
            try:
                with zipfile.ZipFile(candidate) as archive:
                    names = set(archive.namelist())
                    prefixes = [key[:-len(EIA_PATHS[0])] for key in names
                                if key.endswith(EIA_PATHS[0])]
                    for prefix in prefixes:
                        if all(prefix + rel in names for rel in EIA_PATHS):
                            return _validate_eia_catalog([
                                json.loads(archive.read(prefix + rel).decode("utf-8-sig"))
                                for rel in EIA_PATHS
                            ])
            except zipfile.BadZipFile:
                pass
    raise FileNotFoundError(
        "New 1 GW EIA atlas records are missing. Download a fresh complete "
        "EnergyMap repository ZIP, including data/eia2024-1gw-01.json through 07.json."
    )



def _validate_project_localities(parts):
    """Use sourced municipality reference points, never inferred facility sites."""
    positions = {}
    for part in parts:
        if not isinstance(part, list):
            raise ValueError("Project locality collection must be a JSON array")
        for loc in part:
            if not isinstance(loc, dict):
                raise ValueError("Project locality must be a JSON object")
            code = loc.get("id")
            if not isinstance(code, str) or not code or code in positions:
                raise ValueError("Duplicate or invalid locality project ID: " + str(code))
            lat, lon = loc.get("lat"), loc.get("lon")
            if not (isinstance(lat, (int, float)) and not isinstance(lat, bool)
                    and isinstance(lon, (int, float)) and not isinstance(lon, bool)
                    and math.isfinite(lat) and math.isfinite(lon)
                    and -90 <= lat <= 90 and -180 <= lon <= 180):
                raise ValueError("Invalid project locality coordinate: " + code)
            if not all(isinstance(loc.get(field), str) and loc[field].strip()
                       for field in ("name", "state", "referencePlace", "source", "precision", "evidence")):
                raise ValueError("Missing project locality provenance: " + code)
            if not loc["source"].startswith("https://github.com/"):
                raise ValueError("Expected public locality provenance: " + code)
            positions[code] = loc
    return positions


def load_project_localities(source=None):
    """Find seven externally sourced, approximate project-locality mapping files."""
    candidates = [Path(source).expanduser()] if source is not None else list(_candidate_sources())
    for candidate in candidates:
        candidate = Path(candidate).expanduser()
        if candidate.is_dir():
            root = candidate.parent if candidate.name.lower() == "data" else candidate
            if all((root / rel).is_file() for rel in PROJECT_LOCALITY_PATHS):
                return _validate_project_localities([
                    json.loads((root / rel).read_text(encoding="utf-8-sig"))
                    for rel in PROJECT_LOCALITY_PATHS
                ])
        elif candidate.is_file() and (candidate.suffix.lower() == ".zip"
                                      or zipfile.is_zipfile(candidate)):
            try:
                with zipfile.ZipFile(candidate) as archive:
                    names = set(archive.namelist())
                    prefixes = [key[:-len(PROJECT_LOCALITY_PATHS[0])] for key in names
                                if key.endswith(PROJECT_LOCALITY_PATHS[0])]
                    for prefix in prefixes:
                        if all(prefix + rel in names for rel in PROJECT_LOCALITY_PATHS):
                            return _validate_project_localities([
                                json.loads(archive.read(prefix + rel).decode("utf-8-sig"))
                                for rel in PROJECT_LOCALITY_PATHS
                            ])
            except zipfile.BadZipFile:
                pass
    raise FileNotFoundError(
        "The sourced project-locality map layer is missing. Download a fresh complete "
        "EnergyMap repository ZIP with data/project-localities-01.json through 07.json."
    )


def _read_parts(source, paths, missing_message):
    """Read every listed JSON part from a checkout, data folder, ZIP or frozen build."""
    candidates = [Path(source).expanduser()] if source is not None else list(_candidate_sources())
    for candidate in candidates:
        candidate = Path(candidate).expanduser()
        if candidate.is_dir():
            root = candidate.parent if candidate.name.lower() == "data" else candidate
            if all((root / rel).is_file() for rel in paths):
                parts = []
                for rel in paths:
                    if (root / rel).stat().st_size > MAX_JSON_BYTES:
                        raise ValueError(f"Data file too large: {rel}")
                    parts.append(json.loads((root / rel).read_text(encoding="utf-8-sig")))
                return parts
        elif candidate.is_file() and (candidate.suffix.lower() == ".zip"
                                      or zipfile.is_zipfile(candidate)):
            try:
                with zipfile.ZipFile(candidate) as archive:
                    names = set(archive.namelist())
                    prefixes = [key[:-len(paths[0])] for key in names if key.endswith(paths[0])]
                    for prefix in prefixes:
                        if all(prefix + rel in names for rel in paths):
                            parts = []
                            for rel in paths:
                                info = archive.getinfo(prefix + rel)
                                if info.file_size > MAX_JSON_BYTES:
                                    raise ValueError(f"Data file too large: {rel}")
                                parts.append(json.loads(archive.read(info).decode("utf-8-sig")))
                            return parts
            except zipfile.BadZipFile:
                pass
    raise FileNotFoundError(missing_message)


def _valid_point(lat, lon):
    return (isinstance(lat, (int, float)) and not isinstance(lat, bool)
            and isinstance(lon, (int, float)) and not isinstance(lon, bool)
            and math.isfinite(lat) and math.isfinite(lon)
            and -90 <= lat <= 90 and -180 <= lon <= 180)


def _validate_world_catalog(plant_parts, projects):
    """Validate the world layer: approximate ≥1 GW plants and reported projects."""
    plants, seen = [], set()
    for part in plant_parts:
        if not isinstance(part, list):
            raise ValueError("World plant part must be a JSON array")
        for source in part:
            if not isinstance(source, dict):
                raise ValueError("World plant entries must be objects")
            ident = source.get("id")
            if not isinstance(ident, str) or not ident.startswith("world-") or ident in seen:
                raise ValueError("Duplicate or invalid world plant ID: " + str(ident))
            for field in ("name", "country", "region", "energyType", "capacityBasis",
                          "locationPrecision", "article", "sourceOrganization"):
                if not isinstance(source.get(field), str) or not source[field].strip():
                    raise ValueError(f"World plant {ident} missing {field}")
            if source["country"] == US_COUNTRY:
                raise ValueError("U.S. plants belong in the EIA/curated layers: " + ident)
            mw = source.get("capacityMW")
            if not (isinstance(mw, (int, float)) and not isinstance(mw, bool)
                    and math.isfinite(mw) and mw >= 1000):
                raise ValueError("World plant below 1,000 MW: " + ident)
            if not _valid_point(source.get("lat"), source.get("lon")):
                raise ValueError("Invalid coordinates for world plant " + ident)
            if "approximate" not in source["locationPrecision"]:
                raise ValueError("World plant location must be labelled approximate: " + ident)
            if not source["article"].startswith("https://"):
                raise ValueError("World plant source must be https: " + ident)
            seen.add(ident)
            plants.append(dict(source))
    if not isinstance(projects, list):
        raise ValueError(WORLD_PROJECT_PATH + " must contain a JSON array")
    reported = []
    for source in projects:
        if not isinstance(source, dict):
            raise ValueError("World project entries must be objects")
        ident = source.get("id")
        if not isinstance(ident, str) or not ident.startswith("world-bv-") or ident in seen:
            raise ValueError("Duplicate or invalid world project ID: " + str(ident))
        for field in ("name", "country", "region", "status", "capacityBasis", "brief"):
            if not isinstance(source.get(field), str) or not source[field].strip():
                raise ValueError(f"World project {ident} missing {field}")
        if not str(source.get("article", "")).startswith("https://bitcoinversus.tech/"):
            raise ValueError("World project must cite a BitcoinVersus.tech article: " + ident)
        if source.get("recordType") not in CATEGORY_FILTERS[1:]:
            raise ValueError("Unknown world project category: " + ident)
        mw = source.get("capacityMW")
        if mw is not None and not (isinstance(mw, (int, float)) and not isinstance(mw, bool)
                                   and math.isfinite(mw) and mw >= 0):
            raise ValueError("Invalid reported MW for " + ident)
        lat, lon = source.get("lat"), source.get("lon")
        if (lat is None) != (lon is None) or (lat is not None and not _valid_point(lat, lon)):
            raise ValueError("Invalid locality reference for " + ident)
        seen.add(ident)
        reported.append(dict(source))
    return (sorted(plants, key=lambda x: (-x["capacityMW"], x["name"])), reported)


def load_world_catalog(source=None):
    """Load the world plant and reported-project layer (four JSON files)."""
    parts = _read_parts(source, WORLD_PATHS, (
        "The world atlas layer is missing. Download a fresh complete EnergyMap repository "
        "ZIP with data/world-1gw-01.json to 03.json and data/world-reported-projects.json."))
    return _validate_world_catalog(parts[:-1], parts[-1])


def _validate_mining_sites(rows):
    """Bitcoin mining sites: BitcoinVersus.tech-sourced, any size, honest locations."""
    if not isinstance(rows, list):
        raise ValueError(MINING_PATH + " must contain a JSON array")
    seen, sites = set(), []
    for source in rows:
        if not isinstance(source, dict):
            raise ValueError("Mining site entries must be objects")
        ident = source.get("id")
        if not isinstance(ident, str) or not ident.startswith("btc-") or ident in seen:
            raise ValueError("Duplicate or invalid mining site ID: " + str(ident))
        for field in ("name", "operator", "country", "region", "status", "capacityBasis", "brief"):
            if not isinstance(source.get(field), str) or not source[field].strip():
                raise ValueError(f"Mining site {ident} missing {field}")
        if source.get("recordType") != "Bitcoin mining":
            raise ValueError("Mining site must use the Bitcoin mining category: " + ident)
        if not str(source.get("article", "")).startswith("https://bitcoinversus.tech/"):
            raise ValueError("Mining site must cite a BitcoinVersus.tech article: " + ident)
        if source["country"] == US_COUNTRY and not (isinstance(source.get("state"), str)
                                                    and source["state"].strip()):
            raise ValueError("U.S. mining site needs a state: " + ident)
        mw = source.get("capacityMW")
        if mw is not None and not (isinstance(mw, (int, float)) and not isinstance(mw, bool)
                                   and math.isfinite(mw) and mw >= 0):
            raise ValueError("Invalid reported MW for mining site " + ident)
        lat, lon = source.get("lat"), source.get("lon")
        if (lat is None) != (lon is None) or (lat is not None and not _valid_point(lat, lon)):
            raise ValueError("Invalid locality reference for " + ident)
        seen.add(ident)
        sites.append(dict(source))
    return sorted(sites, key=_capacity_order)


def load_mining_sites(source=None):
    """Load every reported Bitcoin mining site."""
    parts = _read_parts(source, (MINING_PATH,), (
        "The Bitcoin mining layer is missing. Download a fresh complete EnergyMap "
        "repository ZIP with data/bitcoin-mining-sites.json."))
    return _validate_mining_sites(parts[0])


def combine_power_catalog(curated, eia):
    """Preserve all curated sites, then append nonduplicate historical EIA plants."""
    extra = [r for r in eia if r["eiaPlantCode"] not in CURATED_EIA_CODES]
    return sorted([*curated, *extra],
                  key=lambda x: (-float(x.get("capacityMW") or 0), x.get("name", "")))


def user_path():
    return Path.home() / ".energymap" / "my-sites.json"


def number(value):
    if value in ("", None):
        return None
    if isinstance(value, bool):
        raise ValueError("Boolean values are not measurements.")
    n = float(value)
    if not math.isfinite(n):
        raise ValueError("Numeric values must be finite.")
    return n


def validate_site(entry):
    if not isinstance(entry, dict):
        raise ValueError("Each site must be an object.")
    result = {key: str(entry.get(key) or "").strip() for key in FIELDS
              if key not in ("lat", "lon", "capacityMW", "productionMW", "energyMWh")}
    if not result["name"] or not result["state"]:
        raise ValueError("Site name and state are required.")
    for key in ("lat", "lon", "capacityMW", "productionMW", "energyMWh"):
        result[key] = number(entry.get(key))
    if (result["lat"] is None) != (result["lon"] is None):
        raise ValueError("Provide both latitude and longitude, or neither.")
    if result["lat"] is not None and not -90 <= result["lat"] <= 90:
        raise ValueError("Latitude must be between -90 and 90.")
    if result["lon"] is not None and not -180 <= result["lon"] <= 180:
        raise ValueError("Longitude must be between -180 and 180.")
    for field in ("capacityMW", "productionMW", "energyMWh"):
        if result[field] is not None and result[field] < 0:
            raise ValueError(f"{field} cannot be negative.")
    if result["energyMWh"] is not None and not result["energyPeriod"]:
        raise ValueError("Reported MWh requires a measurement period.")
    identifier = entry.get("id")
    result["id"] = str(identifier).strip() if identifier is not None else "personal-" + uuid4().hex
    if not result["id"]:
        raise ValueError("Personal site ID cannot be empty.")
    return result



def load_personal_sites(path=None):
    """Read user-owned records without modifying the verified source catalogs."""
    target = Path(path) if path is not None else user_path()
    if not target.exists():
        return []
    with target.open("r", encoding="utf-8") as stream:
        document = json.load(stream)
    if not isinstance(document, list):
        raise ValueError("Personal sites file must contain a JSON array.")
    sites = [validate_site(entry) for entry in document]
    identifiers = [site["id"] for site in sites]
    if len(set(identifiers)) != len(identifiers):
        raise ValueError("Personal sites contain duplicate IDs.")
    if any(not ident.startswith("personal-") for ident in identifiers):
        raise ValueError("Personal site IDs must begin with personal-.")
    return sites


def save_personal_sites(sites, path=None):
    """Atomically persist only user-owned sites; never write source data files."""
    target = Path(path) if path is not None else user_path()
    if not isinstance(sites, list):
        raise ValueError("Personal sites must be a list.")
    cleaned = [validate_site(site) for site in sites]
    ids = [site["id"] for site in cleaned]
    if len(set(ids)) != len(ids):
        raise ValueError("Personal sites contain duplicate IDs.")
    if any(not ident.startswith("personal-") for ident in ids):
        raise ValueError("Cannot save a source-catalog record as a personal site.")
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=target.parent,
                                         prefix=".my-sites-", suffix=".tmp",
                                         delete=False) as stream:
            temporary = Path(stream.name)
            json.dump(cleaned, stream, ensure_ascii=False, indent=2, allow_nan=False)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, target)
    finally:
        if temporary is not None and temporary.exists():
            temporary.unlink()
    return cleaned


def merge_personal_sites(existing, incoming):
    """Import user-owned JSON records; reject duplicate IDs instead of overwriting."""
    current = [validate_site(site) for site in existing]
    additions = [validate_site(site) for site in incoming]
    ids = {site["id"] for site in current}
    if len(ids) != len(current):
        raise ValueError("Existing personal sites contain duplicate IDs.")
    for site in additions:
        if not site["id"].startswith("personal-"):
            raise ValueError("Imported records must have personal- IDs.")
        if site["id"] in ids:
            raise ValueError("Import contains an existing or repeated personal site ID.")
        ids.add(site["id"])
    return current + additions

def state_records(rankings, state):
    return sorted((r for r in rankings if r.get("state") == state
                   and isinstance(r.get("rank"), (int, float))),
                  key=lambda x: (x["rank"], x.get("name", "")))


def national_records(rankings):
    return sorted((r for r in rankings if isinstance(r.get("nationalRank"), (int, float))),
                  key=lambda x: (x["nationalRank"], x.get("name", "")))[:10]



# Every national Top 10 entry is an alternate published profile of a state
# ranking record. Explicit ID relationships prevent fuzzy-name conflation.
NATIONAL_TO_STATE_ID = {
    "27743-1": "27440-1", "27743-2": "27460-1",
    "27743-3": "27460-2", "27743-4": "27320-1",
    "27743-5": "27522-1", "27743-6": "27242-1",
    "27743-7": "26979-1", "27743-8": "27343-1",
    "27743-9": "27460-3", "27743-10": "27440-2",
}
# Those two apparent capacity conflicts refer to published power measures
# that must retain their separate units/scope and original source periods.
CAPACITY_EXPLANATIONS = {
    "27743-6": (
        "Developer's 6,500 MW proposed net onsite generation; "
        "4,960 MW is the separate proposed critical IT load.",
        "https://e2b4.com/investors/",
    ),
    "27743-8": (
        "Developer's updated 4,400 MW proposed gas generation; "
        "the earlier state editorial profile reports 4,500 MW.",
        "https://www.homercityredevelopment.com/project-overview",
    ),
}


def reconcile_data_center_rankings(rankings):
    """Build one canonical site per state profile, preserving national snapshots.

    This keeps the original research JSON untouched. Published project figures
    are planning claims and are not assumed to be commissioned capacity.
    """
    state_rows = [dict(r) for r in rankings if isinstance(r.get("rank"), (int, float))]
    national = {r["id"]: r for r in rankings
                if isinstance(r.get("nationalRank"), (int, float))}
    by_id = {r["id"]: r for r in state_rows}
    if len(by_id) != len(state_rows):
        raise ValueError("Duplicate state-ranking source ID")
    if set(national) != set(NATIONAL_TO_STATE_ID):
        raise ValueError("The national ranking source IDs have changed; review site reconciliation.")
    if len(set(NATIONAL_TO_STATE_ID.values())) != len(national):
        raise ValueError("National rankings contain duplicate state-project mappings")
    for row in state_rows:
        row["recordType"] = "Data centers / campuses"
        row["sourceCollection"] = "State ranking"
        row["capacityBasis"] = "Published project-scale power figure; actual metric varies by source"
        row["capacityScope"] = "Development / design / load measure; refer to project notes"
        row["status"] = "Editorial project profile (status varies; check source)"
        row["sourceID"] = row["id"]
        row["statePublishedMW"] = row.get("capacityMW")
        row["stateArticle"] = row.get("article")
        row["nationalRank"] = None

    for national_id, state_id in NATIONAL_TO_STATE_ID.items():
        if state_id not in by_id:
            raise ValueError("Missing state project for national entry " + national_id)
        national_record, row = national[national_id], by_id[state_id]
        if row["state"] != national_record["state"]:
            raise ValueError("National-to-state mapping crosses states: " + national_id)
        if not isinstance(national_record.get("capacityMW"), (int, float)):
            raise ValueError("Missing national project power figure: " + national_id)
        row["nationalRank"] = national_record["nationalRank"]
        row["nationalSourceID"] = national_id
        row["nationalArticle"] = national_record.get("article")
        row["nationalPublishedMW"] = national_record["capacityMW"]
        row["nationalName"] = national_record["name"]
        row["nationalPublishedDate"] = national_record.get("updated")
        row["statePublishedDate"] = row.get("updated")
        row["capacityMW"] = national_record["capacityMW"]
        row["capacityLabel"] = national_record.get("capacityLabel")
        row["sourceCollection"] = "State + national rankings"
        if national_id in CAPACITY_EXPLANATIONS:
            explanation, primary = CAPACITY_EXPLANATIONS[national_id]
            row["capacityBasis"] = explanation
            row["primarySource"] = primary
            row["capacityScope"] = ("Proposed onsite generation" if national_id == "27743-6"
                                    else "Proposed natural-gas generation")
        else:
            row["capacityBasis"] = "National ranking published project scale; compare scope in source"
        if row["statePublishedMW"] != row["nationalPublishedMW"]:
            row["reconciliationNote"] = (
                f"State ranking published {row['statePublishedMW']:,} MW; "
                f"national ranking published {row['nationalPublishedMW']:,} MW. "
                "These are retained as separate source observations, not silently averaged."
            )
        row["article"] = national_record.get("article") or row.get("article")
        row["updated"] = national_record.get("updated") or row.get("updated")
    return state_rows


def _has_capacity(record):
    value = record.get("capacityMW")
    return (isinstance(value, (int, float)) and not isinstance(value, bool)
            and math.isfinite(value) and value >= 0)


def _capacity_order(record):
    """Sort valid numerical MW first, ties by site name and permanent ID."""
    value = record["capacityMW"] if _has_capacity(record) else None
    return (value is None, -(value if value is not None else 0),
            str(record.get("name") or "").casefold(), str(record.get("id") or ""))


def assign_state_ranks(registry):
    """Rank every distinct site within its state using the same published MW field.

    Equal MW values share a competition-style rank (1, 1, 3).
    Unknown MW remains visible but is intentionally unranked.
    """
    return assign_group_ranks(registry, "state", "stateRank")


def assign_group_ranks(registry, group_field, rank_field):
    """Competition-style MW ranks (1, 1, 3) within each value of group_field."""
    from collections import defaultdict

    grouped = defaultdict(list)
    for site in registry:
        group = site.get(group_field)
        if not isinstance(group, str) or not group.strip():
            raise ValueError(f"Canonical site missing a {group_field}: " + str(site.get("id")))
        grouped[group].append(site)
    for entries in grouped.values():
        previous_mw = None
        last_rank = None
        for position, site in enumerate(sorted(entries, key=_capacity_order), start=1):
            if _has_capacity(site):
                mw = site["capacityMW"]
                if previous_mw != mw:
                    last_rank = position
                site[rank_field] = last_rank
                previous_mw = mw
            else:
                site[rank_field] = None
    return registry


def location_label(record, view=None):
    """State for U.S. views; country (or 'State, USA') for global views."""
    if view in GLOBAL_VIEWS:
        country = record.get("country") or US_COUNTRY
        if country == US_COUNTRY and record.get("state"):
            return f"{record['state']}, USA"
        return country
    return record.get("state") or record.get("country") or ""


def build_national_top_25(projects):
    """An editorially *computed* Top 25, not an extension of the published Top 10.

    Preserve original published nationalRank/record IDs in record details.
    Ties at the 25th position are resolved deterministically by project name,
    not falsely attributed to the original editorial ranking.
    """
    ordered = sorted((site for site in projects if _has_capacity(site)),
                     key=_capacity_order)
    top = ordered[:25]
    if len(top) != 25:
        raise ValueError("Fewer than 25 project profiles have reported MW")
    for rank, site in enumerate(top, start=1):
        site["nationalComputedRank"] = rank
    return top


def build_catalogs(rankings, curated, eia, project_localities=None, world=None, mining=None):
    """One canonical catalog with independently sourced location-reference overlays.

    The U.S. views keep their original membership; the world layer is added
    only to the global views so U.S. state rankings remain unchanged.
    """
    projects = reconcile_data_center_rankings(rankings)
    localities = load_project_localities() if project_localities is None else project_localities
    by_id = {p["id"]: p for p in projects}
    for id_, location in localities.items():
        if id_ not in by_id:
            raise ValueError("Project locality references nonexistent site ID: " + id_)
        project = by_id[id_]
        if project["state"] != location["state"] or project["name"] != location["name"]:
            raise ValueError("Project locality identity mismatch: " + id_)
        if project.get("lat") is not None or project.get("lon") is not None:
            raise ValueError("Project location overlay would replace official site coordinates")
        project["lat"], project["lon"] = location["lat"], location["lon"]
        project["markerKind"] = "locality"
        project["mapReferencePlace"] = location["referencePlace"]
        project["mapLocationSource"] = location["source"]
        project["locationPrecision"] = (
            "Approximate " + location["referencePlace"] + ", " + project["state"]
            + " municipality reference — NOT verified facility coordinates"
        )
        project["mapLocationEvidence"] = location["evidence"]
    # Copy source records so catalog metadata never mutates loaded JSON lists.
    plants = [dict(source) for source in combine_power_catalog(curated, eia)]
    for row in plants:
        row["recordType"] = "Power generation"
        row["capacityScope"] = ("EIA December 2024 operable nameplate" if row.get("eiaPlantCode")
                                else "Curated facility generating capacity")
    registry = [*plants, *projects]
    ids = [row.get("id") for row in registry]
    if len(ids) != len(set(ids)):
        raise ValueError("Duplicate canonical site IDs")
    assign_state_ranks(registry)
    national_top25 = build_national_top_25(projects)
    for row in registry:
        row["country"] = US_COUNTRY
        row["region"] = US_COUNTRY
    world_plants_src, world_projects_src = load_world_catalog() if world is None else world
    world_plants = []
    for source in world_plants_src:
        row = dict(source)
        row["recordType"] = "Power generation"
        row["capacityScope"] = "Approximate installed capacity (general-knowledge world layer)"
        world_plants.append(row)
    world_projects = []
    for source in world_projects_src:
        row = dict(source)
        row["capacityScope"] = "As reported by BitcoinVersus.tech; metric varies by project"
        if row.get("lat") is not None:
            row["markerKind"] = "locality"
            row["mapReferencePlace"] = row.get("referencePlace")
        world_projects.append(row)
    mining_sites = []
    for source in (load_mining_sites() if mining is None else mining):
        row = dict(source)
        row["capacityScope"] = "As reported by BitcoinVersus.tech; site, grid or plan capacity"
        if row.get("lat") is not None:
            row["markerKind"] = "locality"
            row["mapReferencePlace"] = row.get("referencePlace")
        if row.get("country") != US_COUNTRY:
            row.pop("state", None)
        mining_sites.append(row)
    global_registry = [*registry, *world_plants, *world_projects, *mining_sites]
    global_ids = [row.get("id") for row in global_registry]
    if len(global_ids) != len(set(global_ids)):
        raise ValueError("Duplicate global site IDs")
    assign_group_ranks(global_registry, "country", "countryRank")
    def qualified(rows):
        return [r for r in rows if _has_capacity(r) and r["capacityMW"] >= 1000]
    return {
        "Global — all sites": global_registry,
        "Global ≥1 GW": qualified(global_registry),
        "World power plants": world_plants,
        "World reported projects": world_projects,
        "Bitcoin mining — all sites": mining_sites,
        "Bitcoin mining ≥100 MW": [r for r in mining_sites
                                   if _has_capacity(r) and r["capacityMW"] >= MINING_LARGE_MW],
        "Country rankings": global_registry,
        "All sites": registry,
        "All ≥1 GW": qualified(registry),
        "Power plants": plants,
        "EIA plants (2024)": [r for r in plants if r.get("eiaPlantCode")] + [
            # 22 source-overlap entries remain accessible in the historical
            # view, independent of the canonical 303-site map.
            dict(r, recordType="Power generation",
                 capacityScope="EIA December 2024 operable nameplate")
            for r in eia if r["eiaPlantCode"] in CURATED_EIA_CODES],
        "Curated plants": [r for r in plants if r.get("id", "").startswith("operating-us-")],
        "Data centers": projects,
        "Data centers ≥1 GW": qualified(projects),
        "State rankings": registry,
        "National top 25": national_top25,
    }


def sort_catalog(rows, column="capacity", descending=True, view=None):
    """Stable, numeric sorting; unknown MW always last in either direction."""
    if column in ("capacity", "rank"):
        rank_field = ("nationalComputedRank" if view == "National top 25"
                      else "stateRank" if view == "State rankings"
                      else "countryRank" if view == "Country rankings" else "rank")
        value_field = "capacityMW" if column == "capacity" else rank_field
        valid, missing = [], []
        for row in rows:
            value = row.get(value_field)
            if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value):
                valid.append(row)
            else:
                missing.append(row)
        valid.sort(key=lambda x: str(x.get("name", "")).casefold())
        valid.sort(key=lambda x: float(x[value_field]), reverse=descending)
        return valid + sorted(missing, key=lambda r: str(r.get("name", "")).casefold())
    if column == "state":
        return sorted(rows, key=lambda r: (location_label(r, view).casefold(),
                                           str(r.get("id") or "")), reverse=descending)
    if column == "category":
        return sorted(rows, key=lambda r: (marker_class(r), str(r.get("id") or "")),
                      reverse=descending)
    field = {"name": "name"}.get(column, "name")
    return sorted(rows, key=lambda r: (
        str((r.get("nationalName") if column == "name" and view == "National top 25"
             else None) or r.get(field) or "").casefold(),
        str(r.get("id") or "")), reverse=descending)


TABLE_MIN_WIDTHS = {"rank": 42, "name": 145, "state": 53, "category": 100, "capacity": 95}
TABLE_PREF_WIDTHS = {"rank": 52, "name": 280, "state": 84, "category": 175, "capacity": 118}


def table_column_widths(available_width, columns):
    """Fit all list columns into the visible Treeview, without horizontal scrolling."""
    columns = tuple(columns)
    if not columns:
        return {}
    budget = max(len(columns) * 2, int(available_width))
    minimum = {key: TABLE_MIN_WIDTHS[key] for key in columns}
    preferred = {key: TABLE_PREF_WIDTHS[key] for key in columns}
    min_total = sum(minimum.values())
    if budget < min_total:
        # Permit small panes without causing a horizontal scrollbar.
        widths = {key: max(2, minimum[key] * budget // min_total) for key in columns}
    else:
        available_growth = budget - min_total
        desired_growth = sum(preferred[key] - minimum[key] for key in columns)
        fraction = min(1.0, available_growth / desired_growth) if desired_growth else 0
        widths = {key: minimum[key] + int((preferred[key] - minimum[key]) * fraction)
                  for key in columns}
    # Allocate rounding remainder and any extra width to the project name.
    fill_column = "name" if "name" in widths else columns[0]
    widths[fill_column] += budget - sum(widths.values())
    return widths


def row_display_number(record, view, position):
    """Show real computed ranks for ranking views; otherwise the visible row number."""
    if view == "State rankings":
        rank = record.get("stateRank")
        return rank if rank is not None else "N/R"
    if view == "National top 25":
        rank = record.get("nationalComputedRank")
        return rank if rank is not None else "N/R"
    if view == "Country rankings":
        rank = record.get("countryRank")
        return rank if rank is not None else "N/R"
    return position


class EnergyMapApp(tk.Tk):
    """Resizable, read-only desktop atlas preserving the existing vetted datasets."""

    def __init__(self):
        super().__init__()
        self.title("EnergyMap — Global Energy Atlas • BitcoinVersus.Tech")
        apply_bitcoinversus_theme(self)
        screen_w, screen_h = self.winfo_screenwidth(), self.winfo_screenheight()
        self.geometry(f"{min(1460, max(960, screen_w-70))}x{min(860, max(590, screen_h-100))}")
        self.minsize(min(960, screen_w), min(590, screen_h))
        self.rankings, self.operating = load_data()
        self.eia_catalog = load_eia_catalog()
        self.project_localities = load_project_localities()
        self.world_catalog = load_world_catalog()
        self.mining_sites = load_mining_sites()
        self.catalogs = build_catalogs(self.rankings, self.operating, self.eia_catalog,
                                       self.project_localities, self.world_catalog,
                                       self.mining_sites)
        states_geo, world_geo = load_geo_data()
        self.visible = {}
        self.view = tk.StringVar(value=VIEWS[0])
        self.state = tk.StringVar(value=ALL_COUNTRIES)
        self.region_label = tk.StringVar(value="Country")
        self.category = tk.StringVar(value=CATEGORY_FILTERS[0])
        self.technology = tk.StringVar(value=ALL_TECHNOLOGIES)
        self.sort_column = "capacity"
        self.sort_desc = True
        self.search = tk.StringVar()
        self.status = tk.StringVar()

        shell = ttk.Frame(self, padding=(12, 10, 12, 8))
        shell.pack(fill="both", expand=True)
        # Green pill title bar, as on bitcoinversus.tech.
        self.title_bar = tk.Canvas(shell, height=24, bg=BV_BG, highlightthickness=0)
        self.title_bar.pack(fill="x", pady=(0, 6))
        self.title_bar.bind("<Configure>", self._draw_title_bar)
        ttk.Label(shell, text="EnergyMap  /  GLOBAL ENERGY INFRASTRUCTURE ATLAS",
                  font=(BV_FONT, 15, "bold"), foreground=BV_PRIMARY).pack(anchor="w", pady=(0, 2))
        self.summary = tk.StringVar()
        ttk.Label(shell, textvariable=self.summary, font=(BV_FONT, 9)).pack(anchor="w", pady=(0, 10))
        self._update_summary()
        controls = ttk.Frame(shell)
        controls.pack(fill="x", pady=(0, 9))
        first = ttk.Frame(controls)
        first.pack(fill="x")
        ttk.Label(first, text="Dataset").pack(side="left")
        cb = ttk.Combobox(first, textvariable=self.view, values=VIEWS,
                          state="readonly", width=23)
        cb.pack(side="left", padx=(6, 14))
        cb.bind("<<ComboboxSelected>>", lambda _ev: self._change_view())
        ttk.Label(first, textvariable=self.region_label, width=7).pack(side="left")
        self.state_combo = ttk.Combobox(first, textvariable=self.state, values=[ALL_COUNTRIES],
                                        state="readonly", width=19)
        self.state_combo.pack(side="left", padx=(6, 14))
        self.state_combo.bind("<<ComboboxSelected>>", lambda _ev: self.refresh())
        ttk.Label(first, text="Search").pack(side="left")
        ttk.Entry(first, textvariable=self.search, width=26).pack(side="left", padx=(6, 6), fill="x", expand=True)
        ttk.Button(first, text="Clear", command=lambda: self.search.set(""), width=6).pack(side="left")
        second = ttk.Frame(controls)
        second.pack(fill="x", pady=(6, 0))
        ttk.Label(second, text="Category").pack(side="left")
        self.category_combo = ttk.Combobox(second, textvariable=self.category, values=CATEGORY_FILTERS,
                                           state="readonly", width=25)
        self.category_combo.pack(side="left", padx=(6, 16))
        self.category_combo.bind("<<ComboboxSelected>>", lambda _ev: self.refresh())
        ttk.Label(second, text="Energy source").pack(side="left")
        self.technology_combo = ttk.Combobox(second, textvariable=self.technology,
                                             values=(ALL_TECHNOLOGIES,), state="readonly", width=24)
        self.technology_combo.pack(side="left", padx=(6, 12))
        self.technology_combo.bind("<<ComboboxSelected>>", lambda _ev: self.refresh())
        ttk.Button(second, text="Reload data", command=self.reload_from_disk).pack(side="left")
        ttk.Button(second, text="Open source", command=self.open_source).pack(side="left", padx=(8, 0))
        self.search.trace_add("write", lambda *_: self.refresh())

        self.pane = ttk.Panedwindow(shell, orient="horizontal")
        self.pane.pack(fill="both", expand=True)
        left = ttk.Frame(self.pane, padding=2)
        self.pane.add(left, weight=5)
        right = ttk.Panedwindow(self.pane, orient="vertical")
        self.pane.add(right, weight=6)

        ttk.Label(left, text="> PROJECTS & OPERATING PLANTS",
                  style="Heading.TLabel").pack(anchor="w", pady=(2, 8))
        table_frame = ttk.Frame(left)
        table_frame.pack(fill="both", expand=True)
        self.cols = ("rank", "name", "state", "category", "capacity")
        self.tree = ttk.Treeview(table_frame, columns=self.cols, show="headings", selectmode="browse")
        self.headings = {"rank": "Rank", "name": "Project / plant", "state": "Location",
                         "category": "Type", "capacity": "Capacity MW"}
        for key, anchor in (
            ("rank", "center"), ("name", "w"), ("state", "w"),
            ("category", "w"), ("capacity", "e")
        ):
            self.tree.heading(key, text=self.headings[key],
                              command=lambda column=key: self.change_sort(column))
            self.tree.column(key, width=TABLE_MIN_WIDTHS[key], minwidth=1,
                             anchor=anchor, stretch=False)
        self._update_sort_headings()
        yscroll = ttk.Scrollbar(table_frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=yscroll.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        yscroll.grid(row=0, column=1, sticky="ns")
        table_frame.grid_rowconfigure(0, weight=1)
        table_frame.grid_columnconfigure(0, weight=1)
        self.tree.bind("<Configure>", self._fit_table_columns, add="+")
        self.tree.tag_configure("even", background=BV_PANEL, foreground=BV_GREEN)
        self.tree.tag_configure("odd", background=BV_BG, foreground=BV_GREEN)
        self.tree.bind("<<TreeviewSelect>>", lambda _ev: self.on_select())
        self.tree.bind("<Double-1>", lambda _ev: self.open_source())

        map_frame = ttk.Frame(right, padding=(4, 2, 4, 4))
        right.add(map_frame, weight=5)
        self.atlas = AtlasMap(map_frame, states_geo, world_geo, self.select_from_map)
        self.atlas.pack(fill="both", expand=True)
        details = ttk.Frame(right, padding=(5, 5, 5, 1))
        right.add(details, weight=3)
        ttk.Label(details, text="> SELECTED RECORD  /  SOURCE & MEASUREMENTS",
                  style="Heading.TLabel").pack(anchor="w", pady=(0, 6))
        detail_body = ttk.Frame(details)
        detail_body.pack(fill="both", expand=True)
        self.info = tk.Text(detail_body, wrap="word", bg=BV_PANEL, fg=BV_GREEN, relief="flat",
                            insertbackground=BV_GREEN, selectbackground=BV_GREEN,
                            selectforeground=BV_BG, highlightthickness=1,
                            highlightbackground=BV_DIM, highlightcolor=BV_GREEN,
                            font=(BV_FONT, 10), padx=13, pady=10, undo=False)
        scroll = ttk.Scrollbar(detail_body, orient="vertical", command=self.info.yview)
        self.info.configure(yscrollcommand=scroll.set)
        self.info.grid(row=0, column=0, sticky="nsew")
        scroll.grid(row=0, column=1, sticky="ns")
        detail_body.grid_rowconfigure(0, weight=1)
        detail_body.grid_columnconfigure(0, weight=1)
        self.info.tag_configure("heading", font=(BV_FONT, 12, "bold"), spacing3=8,
                                foreground=BV_PRIMARY)
        self.info.tag_configure("field", font=(BV_FONT, 9, "bold"), foreground=BV_PRIMARY,
                                underline=True)
        self.info.configure(state="disabled")
        footer = ttk.Frame(shell)
        # Reserve footer space before the expanding map/list pane is measured.
        footer.pack(side="bottom", fill="x", pady=(8, 0), before=self.pane)
        self.brand_label = tk.Label(
            footer, text="BitcoinVersus.Tech", foreground=BV_BG,
            background=BV_GREEN, font=(BV_FONT, 10, "bold"),
            padx=9, pady=2, borderwidth=0, cursor="hand2"
        )
        self.brand_label.pack(side="left", anchor="sw", padx=(0, 10))
        self.status_label = ttk.Label(footer, textvariable=self.status, anchor="w")
        self.status_label.pack(side="left", fill="x", expand=True)
        self.brand_label.bind("<Button-1>", lambda _ev: webbrowser.open("https://bitcoinversus.tech/"))
        self.bind("<Configure>", self._resize_status)
        self.after_idle(self._initial_layout)
        self._sync_region_filter()
        self._sync_map_mode()
        self.refresh()

    def _draw_title_bar(self, _event=None):
        c = self.title_bar
        c.delete("all")
        w, h = max(80, c.winfo_width()), 22
        r = h / 2
        c.create_oval(1, 1, h, h, fill=BV_GREEN, outline=BV_GREEN)
        c.create_oval(w - h - 1, 1, w - 1, h, fill=BV_GREEN, outline=BV_GREEN)
        c.create_rectangle(r, 1, w - r, h, fill=BV_GREEN, outline=BV_GREEN)
        c.create_text(w / 2, r + 1, text="BitcoinVersus.Tech – EnergyMap Global Atlas",
                      fill=BV_BG, font=(BV_FONT, 9))

    def _is_global(self):
        return self.view.get() in GLOBAL_VIEWS

    def _region_field(self):
        return "country" if self._is_global() else "state"

    def _all_regions(self):
        return ALL_COUNTRIES if self._is_global() else ALL_STATES

    def _sync_region_filter(self):
        field = self._region_field()
        values = sorted({r.get(field) for r in self.catalogs[self.view.get()]
                         if isinstance(r.get(field), str) and r.get(field)})
        self.region_label.set("Country" if field == "country" else "State")
        self.state_combo["values"] = [self._all_regions(), *values]
        if self.state.get() not in self.state_combo["values"]:
            self.state.set(self._all_regions())
        technologies = sorted({r["energyType"] for r in self.catalogs[self.view.get()]
                               if isinstance(r.get("energyType"), str) and r["energyType"]})
        self.technology_combo["values"] = (ALL_TECHNOLOGIES, *technologies)
        if self.technology.get() not in self.technology_combo["values"]:
            self.technology.set(ALL_TECHNOLOGIES)

    def _sync_map_mode(self):
        """Global datasets open on the globe; U.S. datasets on the state map."""
        wanted = "World globe" if self._is_global() else "United States"
        if self.atlas.mode.get() != wanted:
            self.atlas.mode.set(wanted)
            self.atlas.change_mode()

    def _initial_layout(self):
        try:
            width = self.pane.winfo_width()
            if width > 600:
                self.pane.sashpos(0, min(width - 310, max(520, int(width * .60))))
            self.atlas.draw()
        except tk.TclError:
            pass

    def _fit_table_columns(self, event):
        if event.widget is not self.tree:
            return
        for key, width in table_column_widths(max(5, event.width - 10), self.cols).items():
            self.tree.column(key, width=width)

    def _resize_status(self, event):
        if event.widget is self:
            remaining = event.width - self.brand_label.winfo_width() - 50
            self.status_label.configure(wraplength=max(160, remaining))

    def _update_summary(self):
        rows = self.catalogs["Global — all sites"]
        usa = sum(r.get("country") == US_COUNTRY for r in rows)
        self.summary.set(f"{len(rows):,} global records  •  {usa:,} U.S.  •  "
                         f"{len(rows)-usa:,} rest of world  •  "
                         f"{len(self.catalogs['Global ≥1 GW']):,} ≥1 GW  •  "
                         f"{len(self.catalogs['Bitcoin mining — all sites']):,} ₿ mining records  •  "
                         "MW scopes differ")

    RANKED_VIEWS = {"State rankings": "State #", "National top 25": "Top 25 #",
                    "Country rankings": "Country #"}

    def _update_sort_headings(self):
        ranked_view = self.view.get() in self.RANKED_VIEWS
        for key, label in self.headings.items():
            if key == "rank":
                label = self.RANKED_VIEWS.get(self.view.get(), "Row #")
            elif key == "state":
                label = "Location" if self._is_global() else "State"
            arrow = (" ↓" if self.sort_desc else " ↑") if key == self.sort_column else ""
            # Row numbers are positions in the active sort, not a separate ranking.
            sortable = key != "rank" or ranked_view
            command = (lambda column=key: self.change_sort(column)) if sortable else ""
            self.tree.heading(key, text=label + arrow, command=command)

    def change_sort(self, column):
        if column == "rank" and self.view.get() not in self.RANKED_VIEWS:
            return
        if column == self.sort_column:
            self.sort_desc = not self.sort_desc
        else:
            self.sort_column = column
            self.sort_desc = column == "capacity"
        self._update_sort_headings()
        self.refresh()

    def _change_view(self):
        # A new dataset opens unfiltered and in descending numeric MW order.
        # Without resetting the old state/category, users could see an empty
        # view and mistakenly assume source records were never imported.
        self.state.set(self._all_regions())
        self.category.set(CATEGORY_FILTERS[0])
        self.technology.set(ALL_TECHNOLOGIES)
        self.sort_column, self.sort_desc = "capacity", True
        self._sync_region_filter()
        self._sync_map_mode()
        self._update_sort_headings()
        self.refresh()

    def reload_from_disk(self):
        try:
            rankings, operating = load_data()
            eia = load_eia_catalog()
            locations = load_project_localities()
            world = load_world_catalog()
            mining = load_mining_sites()
            states_geo, world_geo = load_geo_data()
        except (OSError, ValueError, zipfile.BadZipFile) as exc:
            messagebox.showerror("Reload failed", str(exc), parent=self)
            return
        self.rankings, self.operating = rankings, operating
        self.eia_catalog = eia
        self.project_localities = locations
        self.world_catalog = world
        self.mining_sites = mining
        self.catalogs = build_catalogs(rankings, operating, eia, locations, world, mining)
        self._update_summary()
        self.atlas.states = tuple(rings_from_features(states_geo))
        self.atlas.countries = tuple(rings_from_features(world_geo))
        self._sync_region_filter()
        self.refresh()

    def records(self):
        items = self.catalogs[self.view.get()]
        if self.state.get() not in (ALL_STATES, ALL_COUNTRIES):
            field = self._region_field()
            items = [r for r in items if r.get(field) == self.state.get()]
        if self.category.get() != CATEGORY_FILTERS[0]:
            items = [r for r in items if r.get("recordType") == self.category.get()]
        if self.technology.get() != ALL_TECHNOLOGIES:
            items = [r for r in items if r.get("energyType") == self.technology.get()]
        needle = self.search.get().strip().casefold()
        if needle:
            items = [r for r in items if needle in " ".join(
                str(r.get(key, "")) for key in (
                    "name", "nationalName", "state", "country", "region", "recordType",
                    "energyType", "brief", "status", "heading", "capacityBasis"
                )).casefold()]
        return sort_catalog(items, self.sort_column, self.sort_desc, self.view.get())

    @staticmethod
    def _capacity_text(cap):
        try:
            value = float(cap)
        except (ValueError, TypeError):
            return "Not stated"
        if not math.isfinite(value):
            return "Not stated"
        return f"{value:,.0f}" if value >= 100 or value == int(value) else f"{value:,.1f}"

    def refresh(self):
        prior = self.tree.selection()
        prior_record = self.visible.get(prior[0]) if prior else None
        prior_id = prior_record.get("id") if prior_record else None
        self.tree.delete(*self.tree.get_children())
        self.visible = {}
        selected = None
        view = self.view.get()
        for index, item in enumerate(self.records()):
            key = str(index)
            self.visible[key] = item
            if prior_id is not None and item.get("id") == prior_id:
                selected = key
            cap = item.get("capacityMW")
            label = self._capacity_text(cap) if cap is not None and cap != "" else "Not stated"
            rank = row_display_number(item, view, index + 1)
            display_name = (item.get("nationalName") if view == "National top 25"
                            else item.get("name"))
            self.tree.insert("", "end", iid=key, tags=("even" if index % 2 == 0 else "odd",),
                             values=(rank, display_name or item.get("name", ""),
                                     location_label(item, view),
                                     marker_class(item), label))
        if selected is None and self.visible:
            selected = "0"
        if selected is not None:
            self.tree.selection_set(selected)
        else:
            self._show_details(None)
        focus = "" if self._is_global() or self.state.get() == ALL_STATES else self.state.get()
        self.atlas.set_records(self.visible, selected, focus)
        mapped = sum(1 for item in self.visible.values() if self.atlas._coordinates(item))
        scope_note = ("State ranks include all site types; MW scopes differ"
                      if view == "State rankings"
                      else "Computed Top 25 of campus plans; not published Top 10"
                      if view == "National top 25"
                      else "Country ranks mix site types; world-layer MW is approximate"
                      if view == "Country rankings"
                      else "BitcoinVersus.tech-reported mining sites; MW = site, grid or plan capacity, not live draw"
                      if view in ("Bitcoin mining ≥100 MW", "Bitcoin mining — all sites")
                      else "World plants: approximate general-knowledge figures; verify before citing"
                      if view in GLOBAL_VIEWS
                      else "MW scopes differ; see record details")
        self.status.set(f"{len(self.visible):,} records  |  {mapped:,} with coordinates  |  "
                        "Click headings to sort  |  " + scope_note)

    def on_select(self):
        sel = self.tree.selection()
        key = sel[0] if sel else None
        self._show_details(self.visible.get(key))
        self.atlas.selected = key
        self.atlas.draw()

    def _show_details(self, item):
        self.info.configure(state="normal")
        self.info.delete("1.0", "end")
        if item:
            self.info.insert("end", str(item.get("name") or "Project") + "\n\n", "heading")
            pairs = (
                ("Operator", item.get("operator")),
                ("Country", item.get("country")),
                ("World region", item.get("region") if item.get("region") != item.get("country") else None),
                ("State", item.get("state")),
                ("Category", item.get("recordType", "Power generation")),
                ("Map type (dot color)", marker_class(item)),
                ("Technology", item.get("energyType")),
                ("Project status / evidence", item.get("status")),
                ("Power measurement scope", item.get("capacityScope")),
                ("Capacity (MW)", item.get("capacityLabel") or item.get("capacityMW")),
                ("Capacity basis", item.get("capacityBasis")),
                ("National publication name", item.get("nationalName")),
                ("State ranking MW (if available)", item.get("statePublishedMW")),
                ("National ranking MW (if available)", item.get("nationalPublishedMW")),
                ("State MW rank (calculated)", item.get("stateRank")),
                ("Country MW rank (calculated)", item.get("countryRank")),
                ("National Top 25 position (calculated)", item.get("nationalComputedRank")),
                ("Original published state rank", item.get("rank")),
                ("Original published Top 10 rank", item.get("nationalRank")),
                ("State profile date", item.get("statePublishedDate")),
                ("National profile date", item.get("nationalPublishedDate")),
                ("Capacity reconciliation", item.get("reconciliationNote")),
                ("Measured power (MW)", item.get("productionMW")),
                ("Energy (MWh)", item.get("energyMWh")),
                ("Energy period", item.get("energyPeriod")),
                ("Data period / last update", item.get("sourcePeriod") or item.get("verificationDate") or item.get("updated")),
                ("Source organization", item.get("sourceOrganization")),
                ("Location precision", item.get("locationPrecision")),
                ("Mapped reference place", item.get("mapReferencePlace") or item.get("referencePlace")),
                ("Map reference evidence", item.get("mapLocationEvidence")),
            )
            for label, value in pairs:
                if (value is None or value == "") and label in (
                    "State", "World region", "Country MW rank (calculated)", "Operator",
                    "State ranking MW (if available)", "National ranking MW (if available)",
                    "State MW rank (calculated)", "National Top 25 position (calculated)",
                    "Original published state rank", "Original published Top 10 rank",
                    "State profile date", "National profile date",
                    "National publication name", "Capacity reconciliation", "Power measurement scope",
                    "Mapped reference place", "Map reference evidence"
                ):
                    continue
                self.info.insert("end", label + ":  ", "field")
                self.info.insert("end", f"{value if value is not None and value != '' else 'Not reported'}\n")
            self.info.insert("end", "\nResearch notes\n", "field")
            self.info.insert("end", str(item.get("brief") or "No additional description") + "\n\n")
            self.info.insert("end", "Main source:  ", "field")
            self.info.insert("end", str(item.get("article") or "Not reported") + "\n")
            for label, field in (("Mapped locality source", "mapLocationSource"),
                                 ("State profile", "stateArticle"),
                                 ("National profile", "nationalArticle"),
                                 ("Primary source", "primarySource"),
                                 ("Related BitcoinVersus.tech article"
                                  if item.get("recordType") == "Bitcoin mining"
                                  else "EIA secondary source", "additionalSource")):
                if item.get(field):
                    self.info.insert("end", label + ":  ", "field")
                    self.info.insert("end", str(item[field]) + "\n")
        self.info.configure(state="disabled")

    def select_from_map(self, key):
        if key in self.visible:
            self.tree.selection_set(key)
            self.tree.see(key)
            self.on_select()

    def open_source(self):
        sel = self.tree.selection()
        item = self.visible.get(sel[0]) if sel else None
        url = (item.get("primarySource") or item.get("article")) if item else None
        if isinstance(url, str) and url.startswith(("https://", "http://")):
            webbrowser.open(url)
        else:
            messagebox.showinfo("No source link", "No source URL is available for the selected record.", parent=self)


if __name__ == "__main__":
    if "--check-data" in sys.argv:
        # Validate what PyInstaller actually bundled, even for --windowed builds.
        try:
            load_data()
            load_geo_data()
            load_eia_catalog()
            load_project_localities()
            load_world_catalog()
            load_mining_sites()
        except (OSError, ValueError, zipfile.BadZipFile, UnicodeError) as exc:
            if sys.stderr is not None:
                print(f"EnergyMap data check failed: {exc}", file=sys.stderr)
            raise SystemExit(1)
        raise SystemExit(0)
    try:
        load_data()
        load_geo_data()
    except (OSError, ValueError, zipfile.BadZipFile, UnicodeError) as exc:
        if not recover_data(exc):
            raise SystemExit(1)
    try:
        EnergyMapApp().mainloop()
    except (OSError, ValueError, zipfile.BadZipFile, UnicodeError) as exc:
        root = tk.Tk()
        root.withdraw()
        messagebox.showerror("EnergyMap load failed", str(exc), parent=root)
        root.destroy()
        raise SystemExit(1)
