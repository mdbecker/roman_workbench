"""Canonical object classes. Existing numeric IDs must never be recycled."""
from importlib.resources import files
import json

TAXONOMY = json.loads(files("roman_workbench").joinpath("data/object_taxonomy.json").read_text(encoding="utf-8"))
CLASS_BY_ID = {entry["id"]: entry for entry in TAXONOMY["classes"]}
assert len(CLASS_BY_ID) == len(TAXONOMY["classes"])
assert len({entry["numeric_id"] for entry in CLASS_BY_ID.values()}) == len(CLASS_BY_ID)
