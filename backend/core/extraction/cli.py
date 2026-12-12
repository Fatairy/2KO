"""Entry point that works with `python -I` (which ignores the current folder):

    python -I backend/core/extraction/cli.py --all
    python -I backend/core/extraction/cli.py check [bundle.json]
    python -I backend/core/extraction/cli.py completeness [bundle.json]
"""
import pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3]))  # repo root
sys.path.pop(1) if len(sys.path) > 1 and sys.path[1] == str(pathlib.Path(__file__).resolve().parent) else None
if len(sys.argv) > 1 and sys.argv[1] == "check":
    from backend.core.extraction import check, extract
    sys.exit(check.run(sys.argv[2] if len(sys.argv) > 2 else extract.data_dir().parents[1] / "derived/claims_extraction.json"))
if len(sys.argv) > 1 and sys.argv[1] == "completeness":
    from backend.core.extraction import completeness, extract
    completeness.run(sys.argv[2] if len(sys.argv) > 2 else extract.data_dir().parents[1] / "derived/claims_extraction.json")
    sys.exit(0)
from backend.core.extraction.__main__ import main
main()
