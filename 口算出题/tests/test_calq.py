import importlib
import os
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


class CalqImportabilityTest(unittest.TestCase):
    def test_generate_problem_type_8_matches_double_digit_multiplication(self):
        original_cwd = os.getcwd()
        temp_dir = tempfile.mkdtemp()
        module = None
        try:
            os.chdir(temp_dir)
            sys.modules.pop("calq", None)
            module = importlib.import_module("calq")
        finally:
            os.chdir(original_cwd)
            if module is not None:
                sys.modules.pop("calq", None)
            shutil.rmtree(temp_dir)

        problem = module.generate_problem(8)
        self.assertIsNotNone(problem)
        self.assertRegex(problem, r"(\d{2}) × (\d{2}) = ")


if __name__ == "__main__":
    unittest.main()
