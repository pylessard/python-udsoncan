import unittest

from udsoncan import MemoryLocation


class TestZeroWidth(unittest.TestCase):
    def test_zero_field_uses_one_byte(self):
        location = MemoryLocation(address=0, memorysize=256)
        self.assertEqual(location.get_address_bytes(), b'\x00')
        self.assertEqual(location.get_memorysize_bytes(), b'\x01\x00')
        location = MemoryLocation(address=1, memorysize=0)
        self.assertEqual(location.get_memorysize_bytes(), b'\x00')
