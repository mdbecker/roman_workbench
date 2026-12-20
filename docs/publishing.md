# Publishing the source-only repository

The public cut consists of the runtime, tests, onboarding documentation and three frozen download recipes. The root .gitignore lists every public file by exact path. To publish a new module, test, or other file, add its path (and any new parent directories) there before staging it.

| Include | Purpose |
|---|---|
| `.gitignore`, `LICENSE`, `CITATION.cff`, `CONTRIBUTING.md`, `README.md`, `pyproject.toml`, `catalog_mirrors.json` | Release boundary, installation, entry point and catalog configuration |
| `roman_workbench/*.py`, `roman_workbench/data/*.csv`, `roman_workbench/data/*.json` | CLI and server, taxonomy, release spec and small target lists |
| `viewer/index.html`, `viewer/lmc-native.js` | Standalone viewer with embedded Native T9f weights, plus its engine source |
| `examples/rest_object_review.py`, `examples/plans/*.json.gz` | REST example and the three plans in the quick start |
| `tests/*.py`, `tests/viewer_runtime_harness.js` | Regression tests. Generate `demo/` before running tests that read it. The live-viewer tests also use the local historical fixture `runs/06_hops99_single_inspect/`. |
| `docs/README.md`, `docs/quick-start.md`, `docs/publishing.md` | Documentation entry points |
| Nine WebP previews in `docs/recipe-gallery/` | Matched Native T9f, Orion, and W4 + L2 recipe previews for the README |

The three downloadable plans preserve the field coordinates, product identifiers, and acquisition settings needed to reproduce the examples. Keep selection rationale, review results, and internal filenames out of public metadata, including compressed plans.

## Keep local

- All of `runs/` and `benchmarks/`, including images, arrays, training checkpoints, labels, exports, private candidate maps and evaluation assignments.
- `demo/`, `.roman-cache/`, `.venv/`, egg-info, bytecode and OS files.
- `.pair`, environment files, private tokens and signed archive URLs.
- `docs/sources/` (including the publisher supplement), `docs/assets/`, research handoffs, organization manifests, and local agent instructions. The full research README refers to material that exists only in a research checkout.

## Licensing before release

Include the complete project LICENSE with distributions so recipients receive the additional nonprofit and output permissions. Direct commercial inquiries to mike@beckerfuffle.com. Check redistribution rights and notices for bundled third-party material, including catalog-derived target lists and any inputs used to produce the embedded viewer weights. Keep a record of any versions already shared under earlier terms. Verify and retain the [contributor acceptance](../CONTRIBUTING.md) for each outside contribution. For earlier outside contributions, obtain explicit permission or verify existing rights before including them in a commercial release. Update the version in CITATION.cff for each release.

### Sources of license wording

| Provision | Source and scope |
|---|---|
| Public base license, including patent defense, cure period and liability disclaimer | The complete [PolyForm Noncommercial 1.0.0 text](https://polyformproject.org/licenses/noncommercial/1.0.0.txt) follows the project supplement. Its institutional permission covers funded university research. The broader all-nonprofits permission is specific to Workbench. |
| Product endorsement | The sentence about the copyright holder and contributors is [BSD 3-Clause, condition 3](https://opensource.org/license/bsd-3-clause). Project-name, service and scientific-result endorsement and the attribution clarification are Workbench additions. |
| Redistribution | Conditions (a) and (b) reproduce [Apache License 2.0 §4(a)–(b)](https://www.apache.org/licenses/LICENSE-2.0.txt). The supplement defines the referenced terms locally and supplies the distribution-level notice and binary alternative. |
| Outputs | The sentence beginning “The output from running” is from [GPLv3 §2](https://opensource.org/license/gpl-3-0). The supplement defines its terms and separately grants permission for self-directed finished works. The project's paid-service boundary and third-party rights clarification remain specific to Workbench. |
| Contributions | The copyright grant uses the operative grant wording from [ASF Individual Contributor License Agreement v2.2 §2](https://www.apache.org/licenses/icla.pdf), the limitation to necessarily infringed patent claims comes from §3, and the authority representation uses the first sentence of §4. The recipient, project scope, paid sublicensing and scope of the patent grant are specific to Workbench. Record the agreement version actually accepted. |

These excerpts are parts of the Roman Workbench terms. They do not offer the project under the complete BSD, Apache or GNU licenses. The copyright and patent grants to Michael Becker are distinct from the permissions he offers downstream users.

## Before the first push

In a new repository, run `git init` from the project root. If publishing from an existing repository, inspect its current index and history first. Stage the public files explicitly:

```sh
git add -- .gitignore LICENSE CITATION.cff CONTRIBUTING.md README.md pyproject.toml catalog_mirrors.json roman_workbench viewer tests examples docs/README.md docs/quick-start.md docs/publishing.md docs/recipe-gallery
git diff --cached --stat
git ls-files
git ls-files -ci --exclude-standard
```

Compare the index against the table above. The last command lists already-tracked files now covered by ignore rules. For a file staged by mistake in a new repository, use `git rm --cached -- PATH` to keep the local copy. Review the actual staged documentation, compressed plans and examples for private content. Test the quick start from a copy of the staged tree with an empty cache.

## If an earlier Git history exists

Run these read-only checks in the actual clone containing the history you intend to publish:

```sh
git log --all --full-history --name-only --format= | sort -u
git rev-list --objects --all | git cat-file --batch-check='%(objecttype) %(objectsize) %(rest)' | sort -k2,2nr | head -50
```

Review paths across branches and tags for historical names of the local-only files, and scan the reachable content for credentials. A deletion in a later commit leaves older blobs reachable. If no history needs preserving, publish the verified allowlist from a fresh repository to an empty remote. If history matters, back up the original privately, remove the identified paths or secret content from all affected refs in a disposable mirror, and repeat both checks and the content scan before publishing. Rotate any exposed credentials. Replacing history on an existing shared remote requires coordination with its collaborators.
