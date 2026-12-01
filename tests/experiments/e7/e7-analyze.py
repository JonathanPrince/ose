"""OSE-008 EXP-007 evidence redaction: the E-5 analyzer with EXP-007's job names.

Usage: python -I e7-analyze.py RAW_DIR OUT_DIR  (passwords in E5_PW_USER / E5_PW_ADMIN)
Same guarantees as tests/experiments/e5/analyze.py: RAW_DIR is deleted on every
exit, output is kept only when complete, only password counts are recorded.
"""
import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location(
    "e5_analyze", Path(__file__).resolve().parent.parent / "e5" / "analyze.py")
an = importlib.util.module_from_spec(spec)
spec.loader.exec_module(an)
an.JOBS = ("E7SETUP", "E7A", "MVSCE02B", "MVSCE02D", "E7C", "E7CJCL", "E7E", "E7EJES", "OSEXP7")
an.main()
