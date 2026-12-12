"""Build the demo scenario: a copy where the big Pump Housing lot fails incoming inspection.

DEMO ONLY. The real data and database are never changed:
- .local/demo-scenario/acme-data   links to every real file, plus one extra inspection report
- .local/demo-scenario/app.sqlite  a copy of .local/fixture.sqlite

The extra report is marked "DEMO SCENARIO" on the page. It fails goods receipt 5000413587
(36,000 pump housings, CMP-ECP-005), so usable stock drops from 50,762 to 14,762 and the
forecast runs short on Wed 16 Dec. Run from the repo root:
    .venv/bin/python demo/make_scenario.py
Then start "demo-backend" (8011) and "demo-frontend" (5174) from .claude/launch.json.
"""
import shutil
from pathlib import Path

import pymupdf

ROOT = Path(__file__).resolve().parent.parent
REAL = (ROOT / "acme-data").resolve()
OUT = ROOT / ".local" / "demo-scenario"
DATA = OUT / "acme-data"
GR = "5000413587"


def mirror(src: Path, dst: Path, keep_real: set[str]) -> None:
    """Make dst a folder of links to src's entries; entries in keep_real become real folders."""
    dst.mkdir(parents=True, exist_ok=True)
    for entry in src.iterdir():
        target = dst / entry.name
        if entry.name in keep_real:
            continue
        if not target.exists() and not target.is_symlink():
            target.symlink_to(entry)


def report(path: Path) -> None:
    doc = pymupdf.open()
    page = doc.new_page(width=595.28, height=841.89)
    y = 60
    def line(text: str, size: float = 10, bold: bool = False, color=(0, 0, 0), gap: float = 16) -> None:
        nonlocal y
        page.insert_text((56, y), text, fontsize=size, fontname="hebo" if bold else "helv", color=color)
        y += gap
    line("DEMO SCENARIO - made for the Keel demo video, not an Acme document", 9, True, (0.8, 0.1, 0.1), 26)
    line("Acme · PLT-HAM · incoming inspection", 9, color=(0.4, 0.4, 0.4), gap=24)
    line("Incoming inspection report", 16, True, gap=22)
    line(f"PLT-HAM · Goods receipt {GR} of 2026-12-08 · PO 4500318932 · SUP-0019 Dongguan Precision Housings", 9, gap=30)
    line("Part: CMP-ECP-005 Pump Housing (die-cast aluminium)", 10, True)
    line("Lot size 36,000 · Sample 315 (AQL 1.0, level II) · Defective 14 · Accept / reject 7 / 8", 10, gap=28)
    line("Findings", 11, True)
    line("14 of 315 housings show porosity at the sealing face; 6 leak in the pressure test (2.5 bar, 60 s).", 10)
    line("Dimensions and weight within tolerance. Packaging undamaged.", 10, gap=28)
    line("Decision", 11, True)
    line("Lot does not meet AQL. Booked to stock as 'unrestricted' by receiving.", 10)
    line("Blocking requested from Supplier Quality. Do not use without a signed concession.", 10, gap=28)
    line("Inspector: Schulz P.", 9, color=(0.4, 0.4, 0.4))
    doc.save(path)


def main() -> None:
    mirror(REAL, DATA, {"acme"})
    mirror(REAL / "acme", DATA / "acme", {"receiving"})
    mirror(REAL / "acme" / "receiving", DATA / "acme" / "receiving", {"PLT-HAM"})
    mirror(REAL / "acme" / "receiving" / "PLT-HAM", DATA / "acme" / "receiving" / "PLT-HAM", set())
    report(DATA / "acme" / "receiving" / "PLT-HAM" / f"inspection_report_{GR}.pdf")
    shutil.copy2(ROOT / ".local" / "fixture.sqlite", OUT / "app.sqlite")
    print("scenario ready:", OUT)


if __name__ == "__main__":
    main()
