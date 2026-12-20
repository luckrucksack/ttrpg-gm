#!/usr/bin/env python3
"""vtt.py — the GM's hands on the Foundry table.

Every operation here is queued for the live Foundry client, which executes it
with Foundry's own API and permission model. Nothing is written to world files
behind Foundry's back, so there is exactly one writer: Foundry itself.

    python3 bridge/foundry/vtt.py status
    python3 bridge/foundry/vtt.py scene create --name "LEC" --image assets/maps/lec.png --zoom 16 --lat 46.5865
    python3 bridge/foundry/vtt.py scene activate --name "LEC"
    python3 bridge/foundry/vtt.py token add --scene "LEC" --actor "Musky Jouse" --x 0.5 --y 0.6
    python3 bridge/foundry/vtt.py draw circle --scene "LEC" --x 0.5 --y 0.4 --r 0.08
    python3 bridge/foundry/vtt.py draw arrow  --scene "LEC" --from 0.2,0.7 --to 0.6,0.4
    python3 bridge/foundry/vtt.py draw text   --scene "LEC" --x 0.05 --y 0.05 --text "Briefing room"
    python3 bridge/foundry/vtt.py ping --x 0.5 --y 0.5
    python3 bridge/foundry/vtt.py chat --content "The gate opens."
    python3 bridge/foundry/vtt.py burn          # build a scene for every map in coords.json

Coordinates given to this CLI are NORMALISED, 0 to 1, across the scene image, so
the GM can point at a feature the way a person points at a screen. The CLI turns
them into pixels using the scene's own dimensions.

Grid sizing. OpenStreetMap tiles have a known ground scale:

    metres per pixel = 156543.03392 * cos(latitude) / 2^zoom

so a map's real ground distance is derivable, and the scene grid is chosen to be
a round number of metres that lands between 48 and 128 pixels per square. Token
size follows from the same arithmetic: a token's width in squares is its real
footprint divided by the square size. A person is 1.5 m; a car is 5 m; a building
is whatever its footprint is. On a city-scale map a person is a fraction of a
square and gets clamped up to the smallest legible size, which is exactly what a
human GM does when they put a party marker on a street map.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent.parent
COORDS = REPO / "campaigns" / "extremophilia" / "maps" / "coords.json"
ENV_FILE = Path.home() / ".hermes" / "profiles" / "ttrpg" / ".env"
TOKEN_KEY = "TTRPG_EVENTS_TOKEN"
BASE = os.environ.get("TTRPG_BRIDGE_URL", "http://127.0.0.1:8765")
SQUARE_CHOICES = [1.5, 3, 5, 10, 15, 30, 50, 100, 150, 250, 500, 1000, 2000, 5000, 10000]


def load_token() -> str:
    token = os.environ.get(TOKEN_KEY)
    if token:
        return token.strip()
    if ENV_FILE.exists():
        for line in ENV_FILE.read_text(errors="replace").splitlines():
            m = re.match(rf"^\s*{TOKEN_KEY}\s*=\s*(.+)$", line)
            if m:
                return m.group(1).strip().strip("'\"")
    sys.exit(f"{TOKEN_KEY} not found in {ENV_FILE}; the bridge would refuse the request")


def call(path: str, payload: dict | None = None, timeout: float = 30.0) -> dict:
    url = BASE + path
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(url, data=data, method="POST" if data else "GET")
    req.add_header("authorization", "Bearer " + load_token())
    if data:
        req.add_header("content-type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as res:
            return json.loads(res.read() or b"{}")
    except urllib.error.HTTPError as exc:
        body = exc.read().decode(errors="replace")
        try:
            return json.loads(body)
        except Exception:
            return {"ok": False, "error": f"HTTP {exc.code}: {body[:300]}"}
    except urllib.error.URLError as exc:
        return {"ok": False, "error": f"receiver unreachable at {BASE}: {exc.reason}"}


def run(op: dict) -> dict:
    payload = {"op": op.pop("op"), **op}
    result = call("/exec/request", payload)
    if not result.get("ok"):
        print(json.dumps(result, indent=2), file=sys.stderr)
        sys.exit(1)
    return result


# --------------------------------------------------------------------------
# scale arithmetic
# --------------------------------------------------------------------------
def metres_per_pixel(zoom: int, lat: float) -> float:
    return 156543.03392 * math.cos(math.radians(lat)) / (2 ** zoom)


def choose_square(mpp: float, wanted: float | None = None) -> float:
    """A round ground distance whose grid lands between 48 and 128 px."""
    if wanted:
        return float(wanted)
    for sq in SQUARE_CHOICES:
        px = sq / mpp
        if 48 <= px <= 128:
            return sq
    return SQUARE_CHOICES[-1]


def token_squares(footprint_m: float, square_m: float) -> float:
    """Token width in grid squares, with a floor that keeps it legible.

    A city map at 100 m per square makes a person one sixtieth of a square, which
    is invisible. A human GM solves that the same way: on a reference map the
    piece is a marker, not a body. The floor is 0.4 of a square, so every token
    reads on screen, and the real footprint is still recorded in the result so
    nobody mistakes the marker for the measurement.
    """
    raw = footprint_m / square_m
    return round(max(0.4, min(12.0, raw)), 3)


# --------------------------------------------------------------------------
# commands
# --------------------------------------------------------------------------
def status() -> None:
    print(json.dumps(call("/health"), indent=2))


def scene_create(a) -> None:
    image_path = Path(a.image)
    width, height = (768, 768)
    if image_path.exists():
        try:
            from PIL import Image  # noqa: PLC0415

            with Image.open(image_path) as img:
                width, height = img.size
        except Exception:
            pass
    mpp = metres_per_pixel(a.zoom, a.lat) if a.zoom and a.lat else None
    square = choose_square(mpp, a.square_m) if mpp else (a.square_m or 15)
    grid_px = max(16, min(400, round(square / mpp))) if mpp else 100
    res = run(
        {
            "op": "scene.create",
            "name": a.name,
            "image": a.foundry_path or a.image,
            "width": width,
            "height": height,
            "grid": grid_px,
            "units": "m",
            "distance": square,
            "scale": {"metres_per_pixel": round(mpp, 4) if mpp else None, "square_m": square},
        }
    )
    res["scale"] = {"metres_per_pixel": round(mpp, 4) if mpp else None, "square_m": square,
                    "grid_px": grid_px, "image_px": [width, height]}
    print(json.dumps(res, indent=2))


def scene_list() -> None:
    res = run({"op": "scene.list"})
    active = res.get("active")
    for s in res.get("scenes", []):
        mark = "*" if s["id"] == active else " "
        print(f"{mark} {s['id']}  {s['name']:<34} grid {s['grid']}px = {s['distance']}{s['units']}")


def scene_patch(a) -> None:
    patch_data = json.loads(a.json)
    print(json.dumps(run({"op": "scene.update", "sceneId": a.id, "patch": patch_data}), indent=2))


def unpause() -> None:
    print(json.dumps(run({"op": "world.unpause"}), indent=2))


def scene_rename(a) -> None:
    print(json.dumps(run({"op": "scene.update", "sceneId": a.id, "patch": {"name": a.name}}), indent=2))


def scene_activate(a) -> None:
    print(json.dumps(run({"op": "scene.activate", "sceneId": a.id, "name": a.name}), indent=2))


def token_add(a) -> None:
    width = token_squares(a.footprint_m, a.square_m)
    res = run(
        {
            "op": "token.create",
            "sceneName": a.scene,
            "sceneId": a.id,
            "actorName": a.actor,
            "actorId": a.actor_id,
            "x": a.x,
            "y": a.y,
            "width": width,
            "height": width,
            "disposition": a.disposition,
            "hidden": a.hidden,
            "unit": "fraction",
        }
    )
    res["footprint"] = {"metres": a.footprint_m, "square_m": a.square_m, "squares": width}
    print(json.dumps(res, indent=2))


def draw(a) -> None:
    shapes = []
    color = a.color
    if a.kind == "circle":
        shapes.append({"type": "circle", "x": a.x, "y": a.y, "radius": a.r, "color": color,
                       "strokeWidth": a.width})
    elif a.kind == "ellipse":
        shapes.append({"type": "ellipse", "x": a.x, "y": a.y, "width": a.w, "height": a.h,
                       "color": color, "strokeWidth": a.width})
    elif a.kind == "rect":
        shapes.append({"type": "rect", "x": a.x, "y": a.y, "width": a.w, "height": a.h,
                       "color": color, "strokeWidth": a.width})
    elif a.kind in ("arrow", "line"):
        x1, y1 = [float(v) for v in a.frm.split(",")]
        x2, y2 = [float(v) for v in a.to.split(",")]
        shapes.append({"type": a.kind, "x": x1, "y": y1, "dx": x2 - x1, "dy": y2 - y1,
                       "color": color, "strokeWidth": a.width, "head": a.head})
    res = run({"op": "draw.create", "sceneName": a.scene, "sceneId": a.id, "shapes": shapes,
               "unit": "fraction"})
    print(json.dumps(res, indent=2))


def ping(a) -> None:
    print(json.dumps(run({"op": "ping", "x": a.x, "y": a.y}), indent=2))


def chat(a) -> None:
    print(json.dumps(run({"op": "chat", "content": a.content, "gmOnly": a.gm_only}), indent=2))


def journal(a) -> None:
    print(json.dumps(run({"op": "journal.create", "name": a.name, "content": a.content}), indent=2))


def burn(a) -> None:
    """One scene per map in coords.json, grid derived from the tile scale."""
    coords = json.loads(COORDS.read_text())
    foundry_dir = Path(a.foundry_assets)
    foundry_dir.mkdir(parents=True, exist_ok=True)
    made = []
    for name, c in coords.items():
        src = REPO / "campaigns" / "extremophilia" / "maps" / f"{name}.png"
        if not src.exists():
            print(f"skip {name}: no map", file=sys.stderr)
            continue
        dest = foundry_dir / f"{name}.png"
        dest.write_bytes(src.read_bytes())
        mpp = metres_per_pixel(c["zoom"], c["lat"])
        square = choose_square(mpp)
        grid_px = max(16, min(400, round(square / mpp)))
        res = run(
            {
                "op": "scene.create",
                "name": a.prefix + name.replace("_", " ").title(),
                "image": f"worlds/deltagreen/assets/maps/{name}.png",
                "width": 768,
                "height": 768,
                "grid": grid_px,
                "units": "m",
                "distance": square,
                "scale": {"metres_per_pixel": round(mpp, 3), "square_m": square},
            }
        )
        made.append({"map": name, "scene": res.get("name"), "sceneId": res.get("sceneId"),
                     "square_m": square, "grid_px": grid_px,
                     "metres_per_pixel": round(mpp, 3)})
        print(f"built {res.get('name')}  {square} m/square, {grid_px} px grid, {mpp:.2f} m/px")
    print(json.dumps(made, indent=2))


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description="The GM's hands on the Foundry table")
    sub = ap.add_subparsers(dest="cmd", required=True)

    sub.add_parser("status")
    sub.add_parser("unpause", help="lift the pause banner so the table is live")

    sc = sub.add_parser("scene", help="scenes")
    scs = sc.add_subparsers(dest="sub", required=True)
    c = scs.add_parser("create")
    c.add_argument("--name", required=True)
    c.add_argument("--image", required=True, help="path on disk, for measuring")
    c.add_argument("--foundry-path", default=None, help="path inside Foundry, e.g. assets/maps/x.png")
    c.add_argument("--zoom", type=int, default=None)
    c.add_argument("--lat", type=float, default=None)
    c.add_argument("--square-m", type=float, default=None, help="force a square size in metres")
    scs.add_parser("list")
    pt = scs.add_parser("patch")
    pt.add_argument("--id", required=True)
    pt.add_argument("--json", required=True, help='callback patch, e.g. {"background":{"src":"worlds/deltagreen/assets/maps/x.png"}}')
    rn = scs.add_parser("rename")
    rn.add_argument("--id", required=True)
    rn.add_argument("--name", required=True)
    a2 = scs.add_parser("activate")
    a2.add_argument("--name", default=None)
    a2.add_argument("--id", default=None)

    tk = sub.add_parser("token", help="tokens")
    tks = tk.add_subparsers(dest="sub", required=True)
    t = tks.add_parser("add")
    t.add_argument("--scene", default=None)
    t.add_argument("--id", default=None)
    t.add_argument("--actor", default=None)
    t.add_argument("--actor-id", default=None)
    t.add_argument("--x", type=float, required=True, help="0-1 across the image")
    t.add_argument("--y", type=float, required=True)
    t.add_argument("--footprint-m", type=float, default=1.5)
    t.add_argument("--square-m", type=float, default=15.0)
    t.add_argument("--disposition", type=int, default=1)
    t.add_argument("--hidden", action="store_true")

    dr = sub.add_parser("draw", help="annotate the map")
    drs = dr.add_subparsers(dest="kind", required=True)
    for kind in ("circle", "ellipse", "rect"):
        d = drs.add_parser(kind)
        d.add_argument("--scene", default=None)
        d.add_argument("--id", default=None)
        d.add_argument("--x", type=float, required=True)
        d.add_argument("--y", type=float, required=True)
        d.add_argument("--color", default="#d21f1f")
        d.add_argument("--width", type=int, default=5)
        if kind == "circle":
            d.add_argument("--r", type=float, required=True, help="radius as fraction of image width")
        if kind in ("ellipse", "rect"):
            d.add_argument("--w", type=float, required=True)
            d.add_argument("--h", type=float, required=True)
    for kind in ("arrow", "line"):
        d = drs.add_parser(kind)
        d.add_argument("--scene", default=None)
        d.add_argument("--id", default=None)
        d.add_argument("--from", dest="frm", required=True, help="x,y as fractions")
        d.add_argument("--to", required=True)
        d.add_argument("--color", default="#d21f1f")
        d.add_argument("--width", type=int, default=5)
        d.add_argument("--head", type=int, default=22)

    p = sub.add_parser("ping")
    p.add_argument("--x", type=float, required=True)
    p.add_argument("--y", type=float, required=True)

    ch = sub.add_parser("chat")
    ch.add_argument("--content", required=True)
    ch.add_argument("--gm-only", action="store_true")

    jo = sub.add_parser("journal")
    jo.add_argument("--name", required=True)
    jo.add_argument("--content", default="")

    b = sub.add_parser("burn", help="a scene for every map in coords.json")
    b.add_argument("--prefix", default="")
    b.add_argument("--foundry-assets",
                   default=os.path.expanduser("~/Library/Application Support/FoundryVTT/Data/worlds/deltagreen/assets/maps"))

    return ap


def main() -> None:
    ap = build_parser()
    a = ap.parse_args()
    if a.cmd == "status":
        return status()
    if a.cmd == "unpause":
        return unpause()
    if a.cmd == "scene":
        if a.sub == "create":
            return scene_create(a)
        if a.sub == "list":
            return scene_list()
        if a.sub == "rename":
            return scene_rename(a)
        if a.sub == "patch":
            return scene_patch(a)
        return scene_activate(a)
    if a.cmd == "token":
        return token_add(a)
    if a.cmd == "draw":
        return draw(a)
    if a.cmd == "ping":
        return ping(a)
    if a.cmd == "chat":
        return chat(a)
    if a.cmd == "journal":
        return journal(a)
    if a.cmd == "burn":
        return burn(a)
    ap.error("unknown command")


if __name__ == "__main__":
    main()
