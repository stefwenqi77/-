import os
import unittest
from unittest.mock import patch

from nl2sql.config import deepseek_model


class ConfigTests(unittest.TestCase):
    def test_deepseek_model_normalizes_v4pro_alias(self):
        with patch.dict(os.environ, {"DEEPSEEK_MODEL": "v4pro"}, clear=False):
            self.assertEqual(deepseek_model(), "deepseek-v4-pro")

    def test_deepseek_model_normalizes_flash_alias(self):
        with patch.dict(os.environ, {"DEEPSEEK_MODEL": "flash"}, clear=False):
            self.assertEqual(deepseek_model(), "deepseek-v4-flash")


if __name__ == "__main__":
    unittest.main()
