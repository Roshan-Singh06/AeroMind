"""Local Windows-only SolidWorks automation bridge.

Runs on loopback only. Requires SolidWorks and pywin32.
"""
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
import json
import os
import re
import traceback

HOST, PORT = "127.0.0.1", 8765
TOKEN = os.environ.get("LEA_CAD_TOKEN") or os.environ.get("JARVIS_CAD_TOKEN", "")
OUTPUT_DIR = Path.home() / "Documents" / "LEA_CAD_OUTPUT"


def create_extruded_block(length_mm, width_mm, height_mm, name):
    try:
        import win32com.client
    except ImportError as exc:
        raise RuntimeError("Install pywin32 using cad_agent/requirements-windows.txt") from exc

    app = win32com.client.Dispatch("SldWorks.Application")
    app.Visible = True
    model = app.NewPart()
    if model is None:
        raise RuntimeError("SolidWorks could not create a new part. Configure a default Part template.")

    selected = model.Extension.SelectByID2("Front Plane", "PLANE", 0, 0, 0, False, 0, None, 0)
    if not selected:
        raise RuntimeError("Could not select Front Plane. Check the active SolidWorks template.")

    sketch = model.SketchManager
    sketch.InsertSketch(True)
    sketch.CreateCornerRectangle(
        -length_mm / 2000.0, -width_mm / 2000.0, 0,
         length_mm / 2000.0,  width_mm / 2000.0, 0
    )
    sketch.InsertSketch(True)

    selected = model.Extension.SelectByID2("Sketch1", "SKETCH", 0, 0, 0, False, 4, None, 0)
    if not selected:
        raise RuntimeError("Could not select the base sketch for extrusion.")

    height_m = height_mm / 1000.0
    feature = model.FeatureManager.FeatureExtrusion2(
        True, False, False, 0, 0, height_m, height_m,
        False, False, False, False, 0, 0,
        False, False, False, False, True, True, True, 0, 0, False
    )
    if feature is None:
        raise RuntimeError("SolidWorks did not create the extrusion feature.")

    model.ViewZoomtofit2()
    model.ShowNamedView2("*Isometric", 7)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    destination = OUTPUT_DIR / f"{name}.sldprt"
    saved = model.SaveAs3(str(destination), 0, 2)
    if not saved:
        raise RuntimeError("SolidWorks reported that the part could not be saved.")
    return str(destination)


class Handler(BaseHTTPRequestHandler):
    def _send(self, status, payload):
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/health":
            return self._send(200, {"status": "ready", "solidworks_agent": True})
        return self._send(404, {"error": "not found"})

    def do_POST(self):
        if self.path != "/create-block":
            return self._send(404, {"error": "not found"})
        if not TOKEN or len(TOKEN) < 24:
            return self._send(503, {"error": "Set LEA_CAD_TOKEN to a random secret of at least 24 characters."})
        if self.headers.get("Authorization") != f"Bearer {TOKEN}":
            return self._send(401, {"error": "unauthorized"})
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if size < 2 or size > 10000:
                return self._send(400, {"error": "invalid request size"})
            payload = json.loads(self.rfile.read(size))
            if payload.get("confirm") is not True:
                return self._send(400, {"error": "explicit confirmation is required"})
            dims = [float(payload[k]) for k in ("length_mm", "width_mm", "height_mm")]
            if any(v < 1 or v > 2000 for v in dims):
                return self._send(400, {"error": "dimensions must be between 1 and 2000 mm"})
            name = re.sub(r"[^A-Za-z0-9_-]", "_", str(payload.get("name", "JARVIS_Block")))[:48]
            path = create_extruded_block(*dims, name)
            return self._send(200, {"status": "created", "file": path, "units": "mm", "dimensions": dims})
        except Exception as exc:
            return self._send(500, {"error": str(exc)})

    def log_message(self, *_args):
        return


if __name__ == "__main__":
    if not TOKEN or len(TOKEN) < 24:
        raise SystemExit("Set JARVIS_CAD_TOKEN to a random secret of at least 24 characters.")
    print(f"LEA SolidWorks agent listening on http://{HOST}:{PORT}")
    print(f"CAD output folder: {OUTPUT_DIR}")
    HTTPServer((HOST, PORT), Handler).serve_forever()
