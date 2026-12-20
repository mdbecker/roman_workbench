"""Loopback REST mailbox for a single, explicitly paired Roman viewer tab."""
import base64
import binascii
from collections import OrderedDict, deque
from hmac import compare_digest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import hashlib
import math
import tempfile
import os
from pathlib import Path
import re
import secrets
import sys
import sysconfig
from threading import Condition
from time import monotonic
from urllib.parse import unquote, urlsplit

API = "/api/v1/"
ID = re.compile(r"[A-Za-z0-9_.-]{1,128}")
MAX_OPERATIONS = 128
MAX_IDS = 4096
MAX_CAPTURE_BYTES = 64 * 1024 * 1024
READ_ACTIONS = {"capture", "probe", "preview_import"}
DISPLAY_ACTIONS = {"set_queue", "set_display", "set_viewport", "set_blink", "inspect_tile",
                   "set_workspace", "set_tool", "set_overlay", "select_objects", "focus_object",
                   "restore_view", "set_object_visibility", "isolate_objects", "set_object_filter",
                   "set_label_preferences", "next_unresolved", "set_loupe"}
MAX_BATCH_ITEMS = 100
WRITE_ACTIONS = {
    "open_dataset", "select_sample", "navigate", "set_queue", "set_display",
    "set_viewport", "set_blink", "set_review", "add_shape", "undo_shape",
    "clear_shapes", "import_reviews", "set_shape_review", "inspect_tile",
    "batch_create", "update_geometry", "duplicate_object", "delete_objects", "undo_edit",
    "redo_edit", "patch_object", "bulk_patch", "set_object_lock", "mark_region",
    "append_objects", "save", "save_reviews",
} | DISPLAY_ACTIONS


# Public metadata for the object commands. The paired viewer validates values against
# current sample geometry, selection, taxonomy, locks and revisions at application.
OBJECT_ARGUMENTS = {
    "select_objects": ["object_ids"], "patch_object": ["object_id", "patch"],
    "batch_create": ["objects"], "update_geometry": ["object_id", "points"],
    "duplicate_object": ["object_id"], "delete_objects": ["object_ids"],
    "undo_edit": [], "redo_edit": [], "set_overlay": ["mode"],
    "set_tool": ["tool"], "focus_object": ["object_id"],
    "set_object_visibility": ["object_ids", "hidden"],
    "set_object_lock": ["object_ids", "locked"],
    "bulk_patch": ["object_ids", "patch"], "set_label_preferences": [],
    "next_unresolved": [], "mark_region": ["points", "classes", "status", "reviewer"],
    "set_workspace": ["mode"], "restore_view": [], "set_object_filter": ["query"],
    "isolate_objects": ["object_ids"], "save": [], "preview_import": ["objects"],
    "set_loupe": [], "append_objects": ["objects"], "save_reviews": [],
}
ARGUMENT_TYPES = {
    "object_id": "string", "object_ids": "array", "objects": "array",
    "patch": "object", "points": "array", "mode": "string", "tool": "string",
    "hidden": "boolean", "locked": "boolean", "classes": "array", "status": "string",
    "reviewer": "string", "query": "string",
}


def action_schemas():
    schemas = {
        name: {
            "type": "object", "required": fields,
            "properties": {field: {"type": ARGUMENT_TYPES[field]} for field in fields},
            "additionalProperties": True,
        }
        for name, fields in OBJECT_ARGUMENTS.items()
    }
    schemas["set_loupe"]["properties"] = {
        "enabled": {"type": "boolean"},
        "scale": {"type": "number", "minimum": 1, "maximum": 32},
        "center": {"type": "array", "items": {"type": "number"}, "minItems": 2, "maxItems": 2},
    }
    return schemas


class Problem(Exception):
    def __init__(self, status, code, message):
        self.status, self.code, self.message = status, code, message


def valid_review_shape(sample, shape):
    """Validate the redundant sky coordinates and optional wavelength evidence."""
    if not isinstance(shape, dict):
        return False
    bands = shape.get("confirmed_bands")
    if bands is not None:
        available = {band["filter"] for band in sample["bands"]}
        if (not isinstance(bands, list) or not all(isinstance(b, str) and b in available for b in bands)
                or len(set(bands)) != len(bands)):
            return False
    points, sky_points = shape.get("points"), shape.get("sky_points")
    if not isinstance(points, list) or not isinstance(sky_points, list) or len(points) != len(sky_points) or not points:
        return False
    def finite_pair(p):
        return isinstance(p, list) and len(p) == 2 and all(type(v) in (int, float) and math.isfinite(v) for v in p)
    center = (sample["width"] - 1) / 2
    r, d = map(math.radians, (sample["ra"], sample["dec"]))
    scale = sample["scale_arcsec"]
    for point, sky in zip(points, sky_points):
        if not finite_pair(point) or not finite_pair(sky):
            return False
        x, y = point
        ra, dec = sky
        if not (0 <= x <= sample["width"]-1 and 0 <= y <= sample["height"]-1 and 0 <= ra < 360 and -90 <= dec <= 90):
            return False
        xi, eta = (math.radians(-(v-center)*scale/3600) for v in (x,y))
        den = math.cos(d)-eta*math.sin(d)
        er = r+math.atan2(xi,den)
        ed = math.atan2(math.sin(d)+eta*math.cos(d),math.hypot(den,xi))
        sr, sd = map(math.radians, (ra,dec))
        h = math.sin((sd-ed)/2)**2 + math.cos(sd)*math.cos(ed)*math.sin((sr-er)/2)**2
        separation = math.degrees(2*math.asin(math.sqrt(max(0,min(1,h)))))*3600
        if separation > scale*.01:
            return False
    return True


def valid_review_regions(sample, annotation):
    from .taxonomy import CLASS_BY_ID
    regions = annotation.get("review_regions", [])
    if not isinstance(regions, list):
        return False
    if annotation.get("coverage_policy") not in (None, "class_specific_v1"):
        return False
    for region in regions:
        if not isinstance(region, dict):
            return False
        classes, points = region.get("classes"), region.get("points")
        status, kind = region.get("status"), region.get("kind")
        if (status not in ("unsearched", "partially_searched", "fully_searched", "adjudicated", "excluded")
                or kind not in ("box", "polygon") or not isinstance(classes, list)
                or not all(isinstance(k, str) and k in CLASS_BY_ID for k in classes)
                or len(set(classes)) != len(classes) or (not classes and status != "excluded")
                or not isinstance(points, list) or len(points) < (2 if kind == "box" else 3)
                or (kind == "box" and len(points) != 2)):
            return False
        for point in points:
            if (not isinstance(point, list) or len(point) != 2
                    or not all(type(v) in (int,float) and math.isfinite(v) for v in point)
                    or not (0 <= point[0] <= sample["width"]-1 and 0 <= point[1] <= sample["height"]-1)):
                return False
        if not all(max(p[i] for p in points) > min(p[i] for p in points) for i in (0,1)):
            return False
    return True


def valid_object_ids(annotations):
    seen = {"object_id": set(), "geometry_id": set()}
    for annotation in annotations.values():
        for shape in annotation["shapes"]:
            for field, ids in seen.items():
                if field in shape:
                    value = shape[field]
                    if not isinstance(value, str) or not ID.fullmatch(value) or value in ids:
                        return False
                    ids.add(value)
    return True


class Dataset:
    def __init__(self, root):
        self.root = root.resolve()
        manifest = self.path("dataset.json")
        if manifest is None:
            raise ValueError("Dataset root must contain dataset.json")
        self.data = json.loads(manifest.read_text())
        self.id = self.data.get("dataset_id")
        if (self.data.get("schema_version") != 2 or not isinstance(self.id, str)
                or not ID.fullmatch(self.id) or not isinstance(self.data.get("samples"), list)):
            raise ValueError("Expected a schema-v2 dataset with a valid ID")
        self.layers = {
            layer["file"]
            for sample in self.data["samples"] for band in sample["bands"]
            for layer in band["layers"].values()
        }

    def reviews(self):
        path = self.root / "reviews.json"
        if path.is_symlink():
            raise Problem(403, "review_path", "Review symlink is not supported")
        raw = path.read_bytes() if path.is_file() else None
        return {"version": hashlib.sha256(raw).hexdigest() if raw is not None else None,
                "reviews": json.loads(raw) if raw is not None else None}

    def save_reviews(self, body):
        current = self.reviews()
        if "version" not in body or body["version"] != current["version"]:
            raise Problem(409, "review_conflict", "Disk reviews changed; reload and reconcile before saving")
        review = body.get("reviews")
        samples = {sample["sample_id"]: sample for sample in self.data["samples"]}
        if (not isinstance(review, dict) or review.get("schema_version") != 2
                or review.get("dataset_id") != self.id
                or not isinstance(review.get("annotations"), dict)
                or not set(review["annotations"]) <= samples.keys()
                or not all(isinstance(v, dict) and isinstance(v.get("shapes"), list)
                           for v in review["annotations"].values())):
            raise Problem(400, "invalid_review", "Expected reviews for this dataset")
        if any(not valid_review_shape(samples[sid], shape)
               for sid, annotation in review["annotations"].items() for shape in annotation["shapes"]):
            raise Problem(400, "invalid_review", "Inconsistent shape coordinates or unavailable confirmed bands")
        if (not valid_object_ids(review["annotations"]) or
                any(not valid_review_regions(samples[sid], annotation)
                    for sid, annotation in review["annotations"].items())):
            raise Problem(400, "invalid_review", "Duplicate object IDs or invalid review regions")
        raw = json.dumps(review, indent=2, allow_nan=False).encode() + b"\n"
        with tempfile.NamedTemporaryFile(dir=self.root, prefix=".reviews-", delete=False) as f:
            temporary = Path(f.name)
            try:
                f.write(raw)
                f.flush()
                os.fsync(f.fileno())
            except BaseException:
                temporary.unlink(missing_ok=True)
                raise
        try:
            os.replace(temporary, self.root / "reviews.json")
        finally:
            temporary.unlink(missing_ok=True)
        return {"version": hashlib.sha256(raw).hexdigest()}

    def path(self, name):
        path = (self.root / name).resolve()
        return path if path.is_relative_to(self.root) and path.is_file() else None

    def summary(self):
        return {"dataset_id": self.id, "name": self.root.name, "accepted": len(self.data["samples"]), "attempts": self.data.get("attempts", [])}


class Mailbox:
    """Own delivery and retry identity. The tab owns science and review state."""
    def __init__(self):
        self.changed = Condition()
        self.tab = None
        self.last_seen = 0
        self.queue = deque()
        self.active = None
        self.operations = OrderedDict()
        self.expired = set()
        self.paused = False

    def expire(self):
        if self.tab and monotonic() - self.last_seen > 45:
            self.disconnect()

    def disconnect(self):
        self.tab = None
        self.paused = False
        self.active = None
        self.queue.clear()
        for op in self.operations.values():
            if op["status"] == "pending":
                op.update(status="outcome_unknown", error={
                    "code": "disconnected", "message": "Tab disconnected. Reconcile state before retrying.",
                })
        self.changed.notify_all()

    def pair(self):
        self.expire()
        if self.tab:
            raise Problem(409, "already_paired", "Disconnect the current viewer first")
        self.paused = False
        self.tab = secrets.token_urlsafe(32)
        self.last_seen = monotonic()
        self.operations.clear()
        self.expired.clear()
        return self.tab

    def submit(self, action):
        self.expire()
        if not self.tab:
            raise Problem(503, "disconnected", "Pair the live viewer first")
        key = action["id"]
        if key in self.operations:
            old = self.operations[key]
            if old["action"] != action:
                raise Problem(409, "operation_conflict", "Operation ID was already used")
            return old
        if self.paused and action["type"] in WRITE_ACTIONS:
            raise Problem(409, "human_control", "Human has paused agent writes")
        if key in self.expired:
            raise Problem(410, "expired", "Operation expired. Reconcile state before retrying.")
        if not key.startswith("_") and len(self.expired) + len(self.operations) >= MAX_IDS:
            raise Problem(429, "session_limit", "Reconnect the viewer to start a new session")
        while len(self.operations) >= MAX_OPERATIONS:
            oldest = next((k for k, op in self.operations.items() if op["status"] != "pending"), None)
            if oldest is None:
                raise Problem(429, "queue_full", "Wait for queued actions to finish")
            self.operations.pop(oldest)
            if not oldest.startswith("_"):
                self.expired.add(oldest)
        op = {"id": key, "action": action, "status": "pending", "captures": {}}
        self.operations[key] = op
        self.queue.append(op)
        self.changed.notify_all()
        return op

    def control(self, paused):
        if type(paused) is not bool:
            raise Problem(400, "invalid_action", "paused must be boolean")
        self.paused = paused
        if paused:
            for op in list(self.queue):
                if op["action"]["type"] in WRITE_ACTIONS:
                    self.queue.remove(op)
                    op.update(status="failed", error={
                        "code": "human_control", "message": "Human takeover cancelled queued action",
                    })
        self.changed.notify_all()

    def poll(self, tab):
        self.last_seen = monotonic()
        self.changed.wait_for(lambda: self.tab != tab or (self.queue and self.active is None), timeout=15)
        if self.tab != tab:
            raise Problem(401, "disconnected", "Viewer disconnected")
        self.last_seen = monotonic()
        if self.queue and self.active is None:
            self.active = self.queue.popleft()
            return self.active["action"]
        return None

    def finish(self, body):
        op = self.active
        if not op or body.get("id") != op["id"]:
            raise Problem(409, "unexpected_result", "Operation is no longer active")
        try:
            frames = body.get("pngs", [])
            if not isinstance(frames, list) or len(frames) > 2:
                raise ValueError
            captures = {
                f"{op['id']}-{index}": base64.b64decode(frame, validate=True)
                for index, frame in enumerate(frames)
            }
            if any(not png.startswith(b"\x89PNG\r\n\x1a\n") for png in captures.values()):
                raise ValueError
        except (ValueError, TypeError, binascii.Error):
            raise Problem(400, "invalid_capture", "Invalid PNG result") from None
        if body.get("error"):
            op.update(status="failed", error=body["error"])
        else:
            op.update(status="succeeded", result=body.get("result"), captures=captures)
        self.active = None
        self.last_seen = monotonic()
        retained = sum(len(png) for item in self.operations.values() for png in item["captures"].values())
        for item in self.operations.values():
            if retained <= MAX_CAPTURE_BYTES or item is op:
                break
            retained -= sum(map(len, item["captures"].values()))
            item["captures"].clear()
        self.changed.notify_all()


class ViewerServer(ThreadingHTTPServer):
    def __init__(self, port, dataset_roots, secret, html, discovery_roots=()):
        self.secret = secret
        self.html = html.replace(b"<html ", b"<html data-live-viewer ", 1)
        self.mailbox = Mailbox()
        self.datasets = {}
        self.discovery_roots = tuple(Path(p).resolve() for p in discovery_roots)
        for root in dataset_roots:
            dataset = Dataset(root)
            if dataset.id in self.datasets:
                raise ValueError(f"Duplicate dataset ID {dataset.id}")
            self.datasets[dataset.id] = dataset
        super().__init__(("127.0.0.1", port), ViewerHandler)
        self.host = f"127.0.0.1:{self.server_port}"

    def refresh_datasets(self):
        for root in self.discovery_roots:
            for path in sorted(root.iterdir()):
                if path.is_symlink() or not path.is_dir() or not (path / "dataset.json").is_file():
                    continue
                try:
                    dataset = Dataset(path)
                except (ValueError, OSError, KeyError, TypeError):
                    continue
                previous = self.datasets.get(dataset.id)
                if previous is None or previous.root == dataset.root:
                    self.datasets[dataset.id] = dataset


class ViewerHandler(BaseHTTPRequestHandler):
    server: ViewerServer

    def log_message(self, format, *args):
        return

    def reply(self, status, content=None, mime="application/json"):
        if mime == "application/json":
            content = json.dumps(content, allow_nan=False).encode()
        elif isinstance(content, str):
            content = content.encode()
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.end_headers()
        self.wfile.write(content)

    def body(self):
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 24 * 1024 * 1024:
                raise Problem(413, "body_size", "Invalid or oversized request body")
            if self.headers.get_content_type() != "application/json":
                raise Problem(415, "content_type", "Expected application/json")
            body = json.loads(self.rfile.read(size), parse_constant=self.invalid_constant)
            if isinstance(body, dict):
                return body
        except (ValueError, UnicodeError, RecursionError):
            pass
        raise Problem(400, "invalid_json", "Expected a JSON object")

    @staticmethod
    def invalid_constant(value):
        raise ValueError(value)

    def do_GET(self):
        self.handle_request()

    def do_POST(self):
        self.handle_request()

    def handle_request(self):
        try:
            self.dispatch()
        except Problem as error:
            try:
                self.reply(error.status, {"error": {"code": error.code, "message": error.message}})
            except (ConnectionError, TimeoutError):
                return
        except (ConnectionError, TimeoutError):
            return
        except OSError:
            self.reply(404, {"error": {"code": "not_found", "message": "Resource unavailable"}})

    def dispatch(self):
        if self.headers.get("Host") != self.server.host:
            raise Problem(403, "host", "Use the advertised loopback URL")
        origin = self.headers.get("Origin")
        if origin and origin != f"http://{self.server.host}":
            raise Problem(403, "origin", "Cross-origin requests are disabled")
        path = urlsplit(self.path).path
        if self.command == "GET" and path in ("/", "/viewer/index.html"):
            return self.reply(200, self.server.html, "text/html; charset=utf-8")
        if not path.startswith(API):
            raise Problem(404, "not_found", "Unknown resource")
        route = path[len(API):]
        prefix, _, secret = self.headers.get("Authorization", "").partition(" ")
        if prefix != "Bearer":
            secret = ""
        owner = compare_digest(secret.encode(), self.server.secret.encode())
        box = self.server.mailbox
        if not owner:
            with box.changed:
                if not box.tab or not compare_digest(secret.encode(), box.tab.encode()):
                    raise Problem(401, "unauthorized", "Use a valid session credential")
        body = self.body() if self.command == "POST" else None

        with box.changed:
            box.expire()
            tab = box.tab if box.tab and compare_digest(secret.encode(), box.tab.encode()) else None
            if not (owner or tab):
                raise Problem(401, "unauthorized", "Use a valid session credential")
            if self.command == "POST" and route == "tab/pair" and owner:
                return self.reply(200, {"token": box.pair()})
            if tab and route == "tab/poll" and self.command == "GET":
                return self.reply(200, {"action": box.poll(tab)})
            if tab and route == "tab/result" and self.command == "POST":
                box.finish(body)
                return self.reply(200, {})
            if tab and route == "tab/control" and self.command == "POST":
                box.control(body.get("paused"))
                return self.reply(200, {"paused": box.paused})
            if route == "taxonomy" and self.command == "GET":
                from .taxonomy import TAXONOMY
                return self.reply(200, TAXONOMY)
            if route == "capabilities" and self.command == "GET":
                return self.reply(200, {
                    "version": 1, "read_actions": sorted(READ_ACTIONS),
                    "write_actions": sorted(WRITE_ACTIONS),
                    "display_actions": sorted(DISPLAY_ACTIONS),
                    "guards": ["expected_revision", "session_epoch", "annotation_revision", "display_revision"],
                    "limits": {"operations": MAX_OPERATIONS, "session_ids": MAX_IDS,
                               "batch_items": MAX_BATCH_ITEMS, "capture_bytes": MAX_CAPTURE_BYTES,
                               "body_bytes": 24*1024*1024},
                    "coordinates": "zero-based continuous parent pixels",
                    "human_control": box.paused,
                    "argument_schemas": action_schemas(),
                })
            if tab and route == "tab/disconnect" and self.command == "POST":
                box.disconnect()
                return self.reply(200, {})
            if self.command == "GET" and route == "datasets":
                self.server.refresh_datasets()
                return self.reply(200, [dataset.summary() for dataset in self.server.datasets.values()])
            if route.startswith("datasets/") and route.endswith("/reviews"):
                dataset = self.server.datasets.get(unquote(route.split("/")[1]))
                if dataset is None:
                    raise Problem(404, "not_found", "Unknown dataset")
                if body is not None and not tab and box.tab:
                    raise Problem(409, "live_session", "Use guarded live review actions while a viewer is paired")
                return self.reply(200, dataset.save_reviews(body) if body is not None else dataset.reviews())
            if self.command == "GET" and route.startswith("datasets/"):
                dataset_response = self.dataset_resource(route)
            else:
                dataset_response = None
                if not owner:
                    raise Problem(403, "forbidden", "Operator credential required")
                return self.operator(route, body, box)
        # Layer reads and socket writes can be large. Keep them outside the mailbox lock.
        if isinstance(dataset_response, Path):
            return self.reply(200, dataset_response.read_bytes(), "application/octet-stream")
        return self.reply(200, dataset_response)

    def dataset_resource(self, route):
        _, _, rest = route.partition("/")
        dataset_id, _, resource = rest.partition("/")
        dataset = self.server.datasets.get(unquote(dataset_id))
        if dataset and resource == "manifest":
            return dataset.data
        if dataset and resource.startswith("layers/"):
            name = unquote(resource.removeprefix("layers/"))
            if name in dataset.layers and (path := dataset.path(name)):
                return path
        raise Problem(404, "not_found", "Unknown dataset resource")

    def operator(self, route, body, box):
        if body is not None and route == "actions":
            key, kind = body.get("id"), body.get("type")
            if (not isinstance(key, str) or not ID.fullmatch(key) or key.startswith("_")
                    or not isinstance(kind, str) or kind not in READ_ACTIONS | WRITE_ACTIONS
                    or not isinstance(body.get("args", {}), dict)):
                raise Problem(400, "invalid_action", "Invalid operation ID, action type or arguments")
            scoped_guards = ("session_epoch", "annotation_revision", "display_revision")
            scoped = any(k in body for k in scoped_guards)
            if scoped and ("expected_revision" in body or
                           any(type(body[k]) is not int for k in scoped_guards if k in body)):
                raise Problem(400, "revision_required", "Supply valid scoped revision guards or a global revision")
            if "expected_revision" in body and type(body["expected_revision"]) is not int:
                raise Problem(400, "revision_required", "Expected revision must be an integer")
            if scoped and kind in READ_ACTIONS and not (
                    "session_epoch" in body and ("annotation_revision" in body or "display_revision" in body)):
                raise Problem(400, "revision_required", "Scoped reads require an epoch and a revision")
            if kind in WRITE_ACTIONS:
                if scoped:
                    required = {"session_epoch", "display_revision" if kind in DISPLAY_ACTIONS else "annotation_revision"}
                    if kind in {"open_dataset", "navigate", "select_sample"}:
                        required |= {"annotation_revision", "display_revision"}
                    if "expected_revision" in body or any(type(body.get(k)) is not int for k in required):
                        raise Problem(400, "revision_required", "Supply valid scoped revision guards or a global revision")
                elif type(body.get("expected_revision")) is not int:
                    raise Problem(400, "revision_required", "Mutations require an expected revision")
            args = body.get("args", {})
            if kind in {"batch_create", "bulk_patch", "delete_objects", "append_objects", "preview_import"}:
                keys = ("objects", "object_ids", "shapes")
                if any(isinstance(args.get(k), list) and len(args[k]) > MAX_BATCH_ITEMS for k in keys):
                    raise Problem(413, "batch_size", "Batch exceeds item limit")
            if kind in WRITE_ACTIONS - {"open_dataset"} and not all(
                isinstance(body.get(name), str) and body[name] for name in ("dataset_id", "sample_id")
            ):
                raise Problem(400, "target_required", "Mutation requires dataset and sample IDs")
            box.submit(body)
            return self.reply(202, {"id": key})
        if body is not None:
            raise Problem(404, "not_found", "Unknown action endpoint")
        if route.startswith("operations/"):
            key = route.removeprefix("operations/")
            if key in box.expired:
                raise Problem(410, "expired", "Operation result expired")
            if key.startswith("_") or key not in box.operations:
                raise Problem(404, "not_found", "Unknown operation")
            result = {k: v for k, v in box.operations[key].items() if k in {"id", "status", "error", "result"}}
            return self.reply(200, result)
        if route.startswith("captures/") and route.endswith(".png"):
            capture = route.removeprefix("captures/").removesuffix(".png")
            key = capture.rsplit("-", 1)[0]
            op = box.operations.get(key)
            if op and capture in op["captures"]:
                return self.reply(200, op["captures"][capture], "image/png")
            raise Problem(410, "expired", "Capture unavailable or expired")
        if route in {"state", "objects", "reviews", "candidates.csv"}:
            if not box.tab and route == "state":
                return self.reply(200, {"connected": False, "ready": False})
            key = "_" + secrets.token_hex(12)
            op = box.submit({"id": key, "type": route, "args": {}})
            if not box.changed.wait_for(lambda: op["status"] != "pending", timeout=10):
                if box.active is not op:
                    box.queue.remove(op)
                    box.operations.pop(key, None)
                raise Problem(504, "tab_timeout", "Viewer has not responded")
            box.operations.pop(key, None)
            if op["status"] != "succeeded":
                raise Problem(503, op["error"]["code"], op["error"]["message"])
            if route == "candidates.csv":
                return self.reply(200, op["result"], "text/csv; charset=utf-8")
            if route == "objects":
                result = op["result"]
                return self.reply(200, {
                    **{k: result.get(k) for k in ("dataset_id", "sample_id", "revision", "session_epoch",
                                                    "annotation_revision", "display_revision")},
                    "objects": result.get("objects", (result.get("review") or {}).get("shapes", [])),
                })
            return self.reply(200, op["result"])
        raise Problem(404, "not_found", "Unknown API route")


def serve(port, roots, discovery_roots=()):
    configured_secret = os.environ.get("ROMAN_VIEWER_TOKEN")
    secret = configured_secret or secrets.token_urlsafe(32)
    html = Path(__file__).resolve().parents[1] / "viewer" / "index.html"
    if not html.is_file():
        html = Path(sysconfig.get_path("data")) / "share" / "roman-workbench" / "index.html"
    with ViewerServer(port, roots, secret, html.read_bytes(), discovery_roots) as server:
        print(f"Viewer: http://{server.host}", flush=True)
        if not configured_secret:
            print(f"Pairing code (local terminal only): {secret}", file=sys.stderr, flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            return
