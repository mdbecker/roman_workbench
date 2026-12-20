"""HTTP-only paired-viewer example; use an isolated registered dataset.

Requires a human to start and pair the viewer. Only the explicitly named
sample is opened. Mutations are opt-in and guarded by the live revision.
"""
import argparse
import json
import os
import time
import uuid
from urllib.request import Request, urlopen


class Client:
    def __init__(self, port, token):
        self.base = f"http://127.0.0.1:{port}/api/v1"
        self.token = token

    def request(self, path, body=None):
        request = Request(
            self.base + path,
            data=None if body is None else json.dumps(body).encode(),
            headers={"Authorization": f"Bearer {self.token}",
                     "Content-Type": "application/json"},
        )
        with urlopen(request, timeout=25) as response:
            return json.load(response)

    def action(self, kind, args, *, dataset=None, sample=None):
        state = self.request("/state")
        if not state.get("connected"):
            raise RuntimeError("Pair the viewer before starting")
        if dataset is not None and state.get("dataset_id") != dataset:
            raise RuntimeError("The active dataset changed")
        if sample is not None and state.get("sample_id") != sample:
            raise RuntimeError("The active sample changed")
        body = {"id": str(uuid.uuid4()), "type": kind, "args": args,
                "expected_revision": state["revision"]}
        if kind != "open_dataset":
            body.update(dataset_id=state["dataset_id"], sample_id=state["sample_id"])
        self.request("/actions", body)
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline:
            op = self.request("/operations/" + body["id"])
            if op["status"] != "pending":
                if op.get("status") != "succeeded":
                    raise RuntimeError(f"Operation {body['id']} ended as {op['status']}; reconcile state")
                return op
            time.sleep(.1)
        raise RuntimeError(f"Operation {body['id']} is unresolved; reconcile before retrying")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--dataset", required=True)
    parser.add_argument("--sample", required=True)
    parser.add_argument("--write-fixture", action="store_true",
                        help="Add two provisional boxed candidates to the disposable sample")
    args = parser.parse_args()
    token = os.environ.get("ROMAN_VIEWER_TOKEN")
    if not token:
        parser.error("Set ROMAN_VIEWER_TOKEN privately")
    client = Client(args.port, token)
    state = client.request("/state")
    if (state.get("dataset_id"), state.get("sample_id")) != (args.dataset, args.sample):
        parser.error("Open the explicitly named registered sample in the paired viewer first")
    if args.write_fixture:
        client.action("batch_create", {"objects": [
            {"kind": "box", "points": [[10, 10], [32, 32]], "label": "jet"},
            {"kind": "box", "points": [[40, 40], [56, 56]], "label": "planetary_nebula"},
        ]}, dataset=args.dataset, sample=args.sample)
        client.action("save", {}, dataset=args.dataset, sample=args.sample)
    current = client.request("/state")
    print(json.dumps({"dataset_id": current["dataset_id"],
                      "sample_id": current["sample_id"],
                      "revision": current["revision"],
                      "objects": current.get("objects", [])}, indent=2))


if __name__ == "__main__":
    main()
