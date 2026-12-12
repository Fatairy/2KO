"""Moved to backend/core/costlog.py (one cost log for the whole project). This shim keeps the experiment scripts working."""
import importlib.util, pathlib, sys
_p = pathlib.Path(__file__).resolve().parents[2] / "backend/core/costlog.py"
_spec = importlib.util.spec_from_file_location("costlog", _p); _m = importlib.util.module_from_spec(_spec)
sys.modules["costlog"] = _m; _spec.loader.exec_module(_m)
if __name__ == "__main__":
    _m.summary(int(sys.argv[2]) if len(sys.argv) > 2 and sys.argv[1] == "--tail" else 0)
