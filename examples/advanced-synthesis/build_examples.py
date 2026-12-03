#!/usr/bin/env python3
"""Build advanced-synthesis example packages and a results CSV.

Usage:
  python examples/advanced-synthesis/build_examples.py
  python examples/advanced-synthesis/build_examples.py --only 02-library-room
  python examples/advanced-synthesis/build_examples.py --out /tmp/adv
"""

from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from recipes import RECIPES, recipe_by_slug  # noqa: E402
from smanp.library import DecisionAPI  # noqa: E402

# Preferred named synthesizers when scoring a package for results.csv.
_PREFERRED_SYNTHS = (
    "AdditiveBOCR",
    "Probabilistic",
    "OperationsOnly",
    "Signed",
    "Standard",
)


def _score_api(api: DecisionAPI) -> tuple[dict, dict]:
    """Return (primary_result, baseline_scores)."""
    syn_id = None
    for name in _PREFERRED_SYNTHS:
        syn = api.decision.synthesizer_by_name(name)
        if syn is not None:
            syn_id = syn.id
            break
    result = api.synthesize(syn_id)
    baseline = api.decision.synthesizer_by_name("Baseline")
    base_scores = api.synthesize(baseline.id)["scores"] if baseline is not None else {}
    return result, base_scores


def build_one(slug: str, out_dir: Path) -> dict[str, object]:
    recipe = recipe_by_slug(slug)
    api = recipe.build()
    path = out_dir / f"{recipe.slug}.smanp"
    api.save(path)
    # Re-open to prove serialization round-trips.
    api2 = DecisionAPI()
    api2.open(path)
    result, base_scores = _score_api(api2)
    row: dict[str, object] = {
        "slug": recipe.slug,
        "title": recipe.title,
        "features": recipe.features,
        "top": result["ranks"][0]["name"] if result["ranks"] else "",
        "warnings": "; ".join(result.get("warnings") or []),
    }
    for name, score in sorted(result["scores"].items()):
        row[f"score_{name}"] = float(score)
    for name, score in sorted(base_scores.items()):
        row[f"base_{name}"] = float(score)
    n_warn = len(result.get("warnings") or [])
    print(f"  {recipe.slug}: top={row['top']} n={len(result['scores'])} warnings={n_warn}")
    return row


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--out",
        type=Path,
        default=HERE,
        help="Output directory (default: this folder)",
    )
    parser.add_argument(
        "--only",
        action="append",
        default=[],
        help="Build only these slugs (repeatable)",
    )
    args = parser.parse_args(argv)
    out_dir: Path = args.out
    out_dir.mkdir(parents=True, exist_ok=True)

    known = {r.slug for r in RECIPES}
    slugs = args.only or [r.slug for r in RECIPES]
    for slug in slugs:
        if slug not in known:
            raise SystemExit(f"Unknown recipe slug: {slug}")

    rows: list[dict[str, object]] = []
    print(f"Building {len(slugs)} package(s) into {out_dir}")
    for slug in slugs:
        rows.append(build_one(slug, out_dir))

    # Merge CSV: keep rows for unselected slugs if CSV exists.
    csv_path = out_dir / "results.csv"
    by_slug: dict[str, dict[str, object]] = {str(r["slug"]): r for r in rows}
    if csv_path.exists() and args.only:
        with csv_path.open(newline="", encoding="utf-8") as fh:
            for old in csv.DictReader(fh):
                if old["slug"] not in by_slug:
                    by_slug[old["slug"]] = dict(old)
    ordered = [by_slug[r.slug] for r in RECIPES if r.slug in by_slug]
    fields: list[str] = []
    for row in ordered:
        for k in row:
            if k not in fields:
                fields.append(str(k))
    with csv_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields)
        writer.writeheader()
        writer.writerows(ordered)
    print(f"Wrote {csv_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
