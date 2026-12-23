import os
import tempfile
import unittest
from unittest.mock import patch

from sentinelcode.inventory import hash_file, open_root


class Inventory(unittest.TestCase):
    def test_absolute_only(self):
        with self.assertRaises(ValueError):
            open_root("local")

    def test_truncated(self):
        with tempfile.TemporaryFile() as stream:
            stream.write(b"abc")
            stream.seek(0)
            fd = stream.fileno()
            with patch("os.read", return_value=b""), self.assertRaises(ValueError):
                hash_file(fd, os.fstat(fd))
