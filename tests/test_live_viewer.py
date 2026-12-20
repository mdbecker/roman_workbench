"""Acceptance scenarios for the public CLI, HTTP API and paired SPA."""
import base64
import copy
import json
import os
from importlib.util import find_spec
from pathlib import Path
import socket
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
def available_port():
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return listener.getsockname()[1]


class LiveViewer(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.port = available_port()
        self.base = f"http://127.0.0.1:{self.port}"
        self.secret = "test-pairing-secret"
        self.env = {**os.environ, "ROMAN_VIEWER_TOKEN": self.secret}

    def launch(self, extra=()):
        fixture = Path(self.temp.name) / "fixtures"
        fixture.mkdir()
        demo = fixture / "demo"
        hops = fixture / "hops"
        # Hardlink immutable science files; review replacement is atomic in the fixture.
        shutil.copytree(ROOT / "demo", demo, copy_function=os.link)
        shutil.copytree(ROOT / "runs/06_hops99_single_inspect", hops, copy_function=os.link)
        self.server = subprocess.Popen(
            [sys.executable, "-m", "roman_workbench.cli", "serve", "--port", str(self.port),
             "--dataset", str(demo),
             "--dataset", str(hops), *extra],
            cwd=ROOT, env=self.env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        )
        self.addCleanup(self.stop_server)
        for _ in range(100):
            if self.server.poll() is not None:
                output = self.server.stdout.read().decode()
                self.fail(f"serve must start and expose the live viewer API. CLI output: {output}")
            try:
                if self.http("/api/v1/datasets")[0] == 200:
                    return
            except OSError:
                pass
            time.sleep(.1)
        self.fail("serve must expose the dataset registry")

    def stop_server(self):
        if self.server.poll() is None:
            self.server.terminate()
            self.server.wait(timeout=10)
        self.server.stdout.close()

    def http(self, path, body=None, auth=True, headers=None):
        headers = dict(headers or {})
        if auth:
            headers["Authorization"] = f"Bearer {self.secret}"
        if body is not None:
            headers["Content-Type"] = "application/json"
        request = Request(self.base + path, None if body is None else json.dumps(body).encode(), headers)
        try:
            response = urlopen(request, timeout=15)
        except HTTPError as error:
            response = error
        with response:
            content = response.read()
            if response.headers.get_content_type() == "application/json":
                content = json.loads(content)
            return response.code, content

    def test_registry_and_access_boundaries(self):
        self.launch()
        dataset = json.loads((ROOT / "demo/dataset.json").read_text())
        self.assertIn(dataset["dataset_id"], [item["dataset_id"] for item in self.http("/api/v1/datasets")[1]])
        self.assertEqual(self.http("/api/v1/datasets", auth=False)[0], 401)
        self.assertEqual(self.http("/api/v1/datasets", headers={"Origin": "https://unpaired.invalid"})[0], 403)
        self.assertEqual(self.http("/api/v1/datasets", headers={"Host": "unpaired.invalid"})[0], 403)
        self.assertEqual(self.http("/README.md")[0], 404)
        self.assertEqual(self.http(f"/api/v1/datasets/{dataset['dataset_id']}/layers/../../README.md")[0], 404)
        self.assertFalse(self.http("/api/v1/state")[1]["connected"])

    def test_discovery_disk_reviews_and_conflict(self):
        root = Path(self.temp.name)
        self.launch(("--dataset-root", str(root)))
        target = root / "new-run"
        target.mkdir()
        manifest = json.loads((ROOT / "demo/dataset.json").read_text())
        manifest["dataset_id"] = "isolated-review-test"
        (target / "dataset.json").write_text(json.dumps(manifest))
        (root / "escape").symlink_to(ROOT / "demo", target_is_directory=True)
        rows = self.http("/api/v1/datasets")[1]
        self.assertIn("isolated-review-test", [r["dataset_id"] for r in rows])
        self.assertNotIn("escape", [r["name"] for r in rows])
        route = "/api/v1/datasets/isolated-review-test/reviews"
        self.assertEqual(self.http(route)[1], {"version": None, "reviews": None})
        review = {"schema_version": 2, "dataset_id": manifest["dataset_id"], "annotations": {}}
        status, receipt = self.http(route, {"version": None, "reviews": review})
        self.assertEqual(status, 200)
        self.assertEqual(json.loads((target / "reviews.json").read_text()), review)
        self.assertEqual(self.http(route, {"version": None, "reviews": review})[0], 409)
        self.assertEqual(self.http(route)[1]["version"], receipt["version"])
        self.assertEqual(self.http(route, {"version": receipt["version"], "reviews": {**review, "dataset_id": "wrong"}})[0], 400)
        self.assertEqual(self.http(route, auth=False)[0], 401)

    def test_disk_review_rejects_inconsistent_coordinates_and_bands(self):
        self.launch()
        from roman_workbench.core import pixel_to_sky
        ds = json.loads((ROOT / "demo/dataset.json").read_text())
        sample = ds["samples"][1]
        pts = [[10, 11], [20, 21]]
        sky = [list(map(float, pixel_to_sky(x,y,sample["ra"],sample["dec"],sample["width"],sample["scale_arcsec"]))) for x,y in pts]
        shape = {"kind":"box","points":pts,"sky_points":sky,"confirmed_bands":["F213"],"label":"jet"}
        review = {"schema_version":2,"dataset_id":ds["dataset_id"],"annotations":{sample["sample_id"]:{"shapes":[shape]}}}
        path = f"/api/v1/datasets/{ds['dataset_id']}/reviews"
        status, receipt = self.http(path, {"version":None,"reviews":review})
        self.assertEqual(status,200)
        for field,value in [("sky_points",[[0,0],sky[1]]),("confirmed_bands",["F999"]),
                            ("confirmed_bands",["F213","F213"]),("confirmed_bands","F213")]:
            invalid = copy.deepcopy(review)
            invalid["annotations"][sample["sample_id"]]["shapes"][0][field] = value
            status, error = self.http(path, {"version":receipt["version"],"reviews":invalid})
            self.assertEqual(status,400,error)
            self.assertEqual(error["error"]["code"],"invalid_review")
            self.assertEqual(self.http(path)[1]["reviews"],review)

    def test_disconnect_marks_delivered_action_unknown(self):
        self.launch()
        status, paired = self.http("/api/v1/tab/pair", {})
        self.assertEqual(status, 200)
        tab_headers = {"Authorization": f"Bearer {paired['token']}"}
        body = {"id": "load-1", "type": "open_dataset", "expected_revision": 0,
                "args": {"dataset_id": "demo"}}
        self.assertEqual(self.http("/api/v1/actions", body)[0], 202)
        self.assertEqual(self.http("/api/v1/tab/poll", auth=False, headers=tab_headers)[1]["action"], body)
        self.assertEqual(self.http("/api/v1/actions", {**body, "args": {"dataset_id": "other"}})[0], 409)
        self.assertEqual(self.http("/api/v1/tab/disconnect", {}, auth=False, headers=tab_headers)[0], 200)
        result = self.http("/api/v1/operations/load-1")[1]
        self.assertEqual(result["status"], "outcome_unknown")
        self.assertEqual(self.http("/api/v1/actions", body)[0], 503)
        self.assertFalse(self.http("/api/v1/state")[1]["connected"])

    def test_object_capabilities_scoped_guards_and_takeover(self):
        self.launch()
        status, capabilities = self.http("/api/v1/capabilities")
        self.assertEqual(status,200)
        self.assertIn("patch_object", capabilities["write_actions"])
        self.assertIn("set_loupe", capabilities["display_actions"])
        self.assertIn("preview_import", capabilities["read_actions"])
        self.assertEqual(capabilities["argument_schemas"]["preview_import"]["required"], ["objects"])
        self.assertIn("object_id", capabilities["argument_schemas"]["patch_object"]["required"])
        self.assertEqual(self.http("/api/v1/taxonomy")[0],200)
        paired = self.http("/api/v1/tab/pair", {})[1]
        tab_headers = {"Authorization": f"Bearer {paired['token']}"}
        request = {"id":"scoped-1", "type":"patch_object", "dataset_id":"demo",
                   "sample_id":"sample", "session_epoch":1, "annotation_revision":2,
                   "args":{"object_id":"o","patch":{"label":"jet"}}}
        self.assertEqual(self.http("/api/v1/actions", {**request,"expected_revision":1})[0],400)
        read = {"id":"read-invalid", "type":"preview_import", "args":{}, "annotation_revision":2}
        self.assertEqual(self.http("/api/v1/actions", read)[0],400)
        self.assertEqual(self.http("/api/v1/actions", {**read,"session_epoch":1,"annotation_revision":"2"})[0],400)
        self.assertEqual(self.http("/api/v1/actions", {**read,"session_epoch":1,"expected_revision":5})[0],400)
        self.assertEqual(self.http("/api/v1/actions", request)[0],202)
        self.assertEqual(self.http("/api/v1/tab/control", {"paused":True})[0],404)
        self.assertEqual(self.http("/api/v1/tab/control", {"paused":True}, auth=False, headers=tab_headers)[0],200)
        self.assertEqual(self.http("/api/v1/operations/scoped-1")[1]["error"]["code"],"human_control")
        self.assertEqual(self.http("/api/v1/actions", {**request,"id":"scoped-2"})[0],409)
        self.assertEqual(self.http("/api/v1/tab/control", {"paused":False}, auth=False, headers=tab_headers)[0],200)
        self.assertEqual(self.http("/api/v1/actions", {**request,"id":"scoped-3"})[0],202)
        self.assertEqual(self.http("/api/v1/tab/poll", auth=False, headers=tab_headers)[1]["action"]["id"],"scoped-3")

    def test_browser_free_viewer_rest_roundtrip(self):
        self.launch()
        from test_viewer_runtime import run_viewer
        run_viewer(self, base=self.base, token=self.secret)
        dataset = Path(self.temp.name) / "fixtures" / "demo"
        saved = json.loads((dataset / "reviews.json").read_text())
        sample = json.loads((dataset / "dataset.json").read_text())["samples"][0]
        shapes = saved["annotations"][sample["sample_id"]]["shapes"]
        self.assertEqual([shape["label"] for shape in shapes], ["jet", "galaxy"])
        self.assertTrue(all(shape["eligibility"] == "candidate" for shape in shapes))
        # Unconfirmed annotations must not produce positives or implicit negatives.
        output = Path(self.temp.name) / "browser-free-training"
        subprocess.run([sys.executable, "-m", "roman_workbench.cli", "export",
                        "--dataset", str(dataset), "--annotations", str(dataset / "reviews.json"),
                        "--out", str(output), "--allow-synthetic", "--classes", "jet", "galaxy"],
                       check=True, capture_output=True)
        self.assertEqual(json.loads((output / "coco.json").read_text())["annotations"], [])
        self.assertEqual(json.loads((output / "coco.json").read_text())["images"], [])

    @unittest.skipUnless(os.environ.get("ROMAN_RUN_BROWSER_TESTS") == "1" and find_spec("playwright"),
                         "Optional visual browser test; browser-free suite is the default")
    def test_live_inspection_review_and_conflicts(self):
        self.launch()
        from playwright.sync_api import sync_playwright

        playwright = sync_playwright().start()
        self.addCleanup(playwright.stop)
        browser = playwright.chromium.launch()
        self.addCleanup(browser.close)
        page = browser.new_page()
        page.goto(self.base)
        page.get_by_label("Viewer pairing code").fill(self.secret)
        page.get_by_role("button", name="Pair REST").click()
        for _ in range(40):
            if self.http("/api/v1/state")[1]["connected"]:
                break
            time.sleep(.1)
        else:
            self.fail("viewer did not pair")

        count = 0
        def action(kind, args=None, target=None, expected=None, previous=None):
            nonlocal count
            count += 1
            body = previous or {"id": f"test-{count}", "type": kind, "args": args or {}}
            if target:
                body.update(dataset_id=target["dataset_id"], sample_id=target["sample_id"])
            if expected is not None:
                body["expected_revision"] = expected
            status, response = self.http("/api/v1/actions", body)
            self.assertEqual(status, 202, response)
            for _ in range(100):
                _, result = self.http(f"/api/v1/operations/{body['id']}")
                if result["status"] != "pending":
                    return body, result
                time.sleep(.05)
            self.fail(f"Action {kind} did not complete")

        def succeeded(*args, **kwargs):
            _, operation = action(*args, **kwargs)
            self.assertEqual(operation["status"], "succeeded", operation)
            return operation["result"]

        def state():
            return self.http("/api/v1/state")[1]

        demo = json.loads((ROOT / "demo/dataset.json").read_text())
        hops = json.loads((ROOT / "runs/06_hops99_single_inspect/dataset.json").read_text())
        for dataset, width in [(hops, 256), (demo, 64)]:
            succeeded("open_dataset", {"dataset_id": dataset["dataset_id"]}, expected=state()["revision"])
            current = state()
            self.assertEqual(current["sample_id"], dataset["samples"][0]["sample_id"])
            succeeded("set_display", {"a": "F213", "b": "F158", "mark": True},
                      current, current["revision"])
            current = state()
            midpoint = dataset["samples"][0]["width"] / 2
            succeeded("set_viewport", {"width": width, "center": [midpoint, midpoint]},
                      current, current["revision"])
            capture = succeeded("capture", {"mode": "blink_pair"})
            self.assertEqual([frame["band"] for frame in capture["frames"]], ["F213", "F158"])
            self.assertEqual(capture["state"]["crop"], {"x": midpoint-width/2, "y": midpoint-width/2, "w": width})
            self.assertEqual(capture["state"]["revision"], capture["state"]["painted_revision"])
            frames = []
            for frame in capture["frames"]:
                status, png = self.http(f"/api/v1/captures/{frame['id']}.png")
                self.assertEqual(status, 200)
                self.assertTrue(png.startswith(base64.b64decode("iVBORw0KGgo=")))
                frames.append(png)
                if width == 256 and os.environ.get("ROMAN_TEST_CAPTURE_DIR"):
                    path = Path(os.environ["ROMAN_TEST_CAPTURE_DIR"]) / f"{frame['band']}.png"
                    path.write_bytes(png)
            self.assertNotEqual(*frames)

        # Switching primary bands loads the selected band's quality metadata lazily.
        current = state()
        switched = succeeded("set_display", {"a":"F158","b":"F106","derived":"weight"},
                             current, current["revision"])
        self.assertEqual(switched["display"]["a"], "F158")
        switched = succeeded("set_display", {"a":"F062","b":"F213","derived":"valid",
                             "preset":"pn","contrastScope":"local"}, switched, switched["revision"])
        self.assertEqual(switched["display"]["a"],"F062")
        self.assertEqual(switched["display"]["contrastScope"],"local")
        # Validity must match the raw binary array, independently of contrast.
        pixels = page.evaluate("""() => {
            const b=arrays.F062, rgba=images[3].data;
            return b.valid.every((v,i)=>rgba[i*4]===(v?255:0));
        }""")
        self.assertTrue(pixels)
        switched = succeeded("set_display", {"contrastScope":"locked"}, switched, switched["revision"])
        locked = switched["display"]["locked_bounds"]
        self.assertIn("F062",locked)
        switched = succeeded("set_viewport", {"width":64,"center":[40,40]},switched,switched["revision"])
        self.assertEqual(switched["display"]["locked_bounds"],locked)
        switched = succeeded("set_display", {"contrastScope":"global"},switched,switched["revision"])

        switched = succeeded("set_display", {"a":"F213","b":"F158","derived":"difference"},
                             switched, switched["revision"])
        before = state()
        page.get_by_role("button", name="Fit", exact=True).click()
        after = state()
        self.assertGreater(after["revision"], before["revision"])
        self.assertEqual(after["crop"]["w"], 128)
        _, stale = action("add_shape", {"kind": "point", "points": [[5, 5]]}, before, before["revision"])
        self.assertEqual(stale["error"]["code"], "stale_state")
        succeeded("set_review", {"visibility": "visible", "classification": "jet"},
                  after, after["revision"])
        after = state()
        body, result = action("add_shape", {"kind": "box", "points": [[5, 6], [20, 30]]},
                              after, after["revision"])
        self.assertEqual(result["status"], "succeeded", result)
        self.assertEqual(action("add_shape", previous=body)[1], result)
        self.assertEqual(len(state()["review"]["shapes"]), 1)
        self.assertIn("box", page.locator("#shapes").inner_text())
        current = state()
        succeeded("set_shape_review", {"index": 0, "label":"jet", "morphology":"aligned knots",
                  "association":"supported", "artifact_risk":"low", "eligibility":"eligible", "confirmed_bands":["F213"]},
                  current, current["revision"])
        current = state()
        tiled = succeeded("inspect_tile", {"width":64, "overlap":0.25, "index":0, "blind":True},
                          current, current["revision"])
        self.assertFalse(tiled["display"]["mark"])
        self.assertEqual(tiled["tile_plan"]["total"], 9)
        reviews = self.http("/api/v1/reviews")[1]
        self.assertEqual(reviews["schema_version"], 2)
        self.assertEqual(reviews["annotations"][after["sample_id"]]["shapes"][0]["confirmed_bands"],["F213"])
        self.assertEqual(len(reviews["annotations"][after["sample_id"]]["shapes"][0]["sky_points"]), 2)
        for field,value in [("sky_points",[[0,0],[0,0]]),("confirmed_bands",["F999"]),
                            ("confirmed_bands",["F213","F213"])]:
            bad=copy.deepcopy(reviews)
            bad["annotations"][after["sample_id"]]["shapes"][0][field]=value
            _,rejected=action("import_reviews",bad,state(),state()["revision"])
            self.assertEqual(rejected["status"],"failed")
            self.assertEqual(rejected["error"]["code"],"invalid_review")
            self.assertEqual(self.http("/api/v1/reviews")[1]["annotations"],reviews["annotations"])
        succeeded("import_reviews", reviews, state(), state()["revision"])
        self.assertEqual(len(state()["review"]["shapes"]), 1)
        reviews_file = Path(self.temp.name) / "reviews.json"
        reviews_file.write_text(json.dumps(reviews))
        output = Path(self.temp.name) / "training"
        subprocess.run(
            [sys.executable, "-m", "roman_workbench.cli", "export", "--dataset", str(ROOT / "demo"),
             "--annotations", str(reviews_file), "--out", str(output), "--allow-synthetic"],
            check=True, capture_output=True,
        )
        annotation = json.loads((output / "coco.json").read_text())["annotations"][0]
        self.assertEqual(annotation["bbox"], [5, 6, 15, 24])
        before_batch = state()
        first_id = before_batch["review"]["shapes"][0]["object_id"]
        succeeded("batch_create", {"objects": [
            {"kind": "box", "points": [[35, 35], [45, 45]], "label": "planetary_nebula"},
            {"kind": "box", "points": [[50, 50], [60, 60]], "label": "jet"},
        ]}, before_batch, before_batch["revision"])
        current = state()
        objects = current["review"]["shapes"]
        self.assertEqual(len(objects), 3)
        self.assertEqual(objects[0]["object_id"], first_id)
        self.assertEqual(len({shape["object_id"] for shape in objects}), 3)
        self.assertIn("planetary_nebula", page.locator("#objectList").inner_text())
        second_id = objects[1]["object_id"]
        succeeded("patch_object", {"object_id": second_id, "patch": {"label": "galaxy"}},
                  current, current["revision"])
        current = state()
        self.assertEqual(current["review"]["shapes"][1]["label"], "galaxy")
        self.assertEqual(current["review"]["shapes"][0]["label"], "jet")
        succeeded("save", {}, current, current["revision"])
        persisted = self.http(f"/api/v1/datasets/{current['dataset_id']}/reviews")[1]
        self.assertEqual(persisted["reviews"]["annotations"][current["sample_id"]]["shapes"][1]["label"], "galaxy")
        page.get_by_role("button", name="Disconnect REST").click()
        for _ in range(40):
            if not state()["connected"]:
                break
            time.sleep(.1)
        else:
            self.fail("viewer did not disconnect")
        self.assertEqual(self.http("/api/v1/actions", body)[0], 503)


if __name__ == "__main__":
    unittest.main()
