"""Run the suite and reject unexpected skips in either dependency matrix leg."""
import unittest
from pathlib import Path

root = Path(__file__).resolve().parent
suite = unittest.defaultTestLoader.discover(str(root))
result = unittest.TextTestRunner(verbosity=2).run(suite)
expected = 0
if len(result.skipped) != expected:
    print(f"Unexpected skipped tests: expected {expected}, got {result.skipped}")
    raise SystemExit(1)
raise SystemExit(not result.wasSuccessful())
