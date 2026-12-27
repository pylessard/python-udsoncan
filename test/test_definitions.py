from udsoncan import DataIdentifier, Routine, Units
from test.UdsTest import UdsTest

class TestDefinitions(UdsTest):
    def test_resistance_and_power_symbols(self):
        self.assertEqual(Units.ohm.symbol, 'Ω')
        self.assertEqual(Units.watt.symbol, 'W')

    def test_micro_and_milli_symbols(self):
        self.assertEqual(Units.Prefixs.micro.symbol, 'μ')
        self.assertEqual(Units.Prefixs.milli.symbol, 'm')

    def test_data_identifier_name_from_id(self):
        for i in range(0x10000):
            name = DataIdentifier.name_from_id(i)
            self.assertTrue(isinstance(name, str))

    def test_routine_name_from_id(self):
        for i in range(0x10000):
            name = Routine.name_from_id(i)
            self.assertTrue(isinstance(name, str))

