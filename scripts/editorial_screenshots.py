"""Capture real application views for an editorial feature, without changing application code."""
import sys
import time
from pathlib import Path
from PIL import ImageGrab
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "desktop"))
from energymap import EnergyMapApp
out = Path("editorial-screenshots")
out.mkdir(exist_ok=True)
app = EnergyMapApp()
try:
    app.geometry("1400x880+0+0")
    app.update()
    app.atlas.stop_spin()
    for name, view in [("global", "Global — all sites"), ("mining", "Bitcoin mining — all sites"), ("us", "All sites")]:
        app.view.set(view)
        app._change_view()
        app.update_idletasks()
        app.update()
        app.atlas.stop_spin()
        time.sleep(0.5)
        app.update()
        x, y, w, h = app.winfo_rootx(), app.winfo_rooty(), app.winfo_width(), app.winfo_height()
        ImageGrab.grab(bbox=(x, y, x+w, y+h)).save(out / (name + ".png"))
        print(name, len(app.tree.get_children()), app.atlas.mode.get(), len(app.atlas.point_hits), flush=True)
finally:
    app.destroy()
