import unittest

from udsoncan import Filesize


class TestFileWidth(unittest.TestCase):
    def test_large_size_boundary(self):
        for bits in (8, 32, 56, 64):
            value = 1 << bits
            self.assertEqual(Filesize(value - 1).get_width(), bits // 8)
            size = Filesize(uncompressed=1, compressed=value)
            self.assertEqual(size.get_width(), bits // 8 + 1)
            self.assertEqual(int.from_bytes(size.get_compressed_bytes(), 'big'), value)
