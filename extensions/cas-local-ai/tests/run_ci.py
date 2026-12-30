"""Run the suite and reject unexpected skips in either dependency matrix leg."""
import os
import unittest
from pathlib import Path

root = Path(__file__).resolve().parent
suite = unittest.defaultTestLoader.discover(str(root))
result = unittest.TextTestRunner(verbosity=2).run(suite)
expected = {"without": 3, "with": 0}[os.environ["EXPECT_NUMPY"]]
if len(result.skipped) != expected:
    print(f"Unexpected skipped tests: expected {expected}, got {result.skipped}")
    raise SystemExit(1)
raise SystemExit(not result.wasSuccessful())
