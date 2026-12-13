"""Discover offline bridge tests without requiring a local installation."""
from pathlib import Path
import sys
import unittest

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "src" / "bridge"))

if __name__ == "__main__":
    suite = unittest.defaultTestLoader.discover(str(root / "tests"))
    if not suite.countTestCases():
        sys.exit("No bridge tests discovered")
    sys.exit(not unittest.TextTestRunner().run(suite).wasSuccessful())
