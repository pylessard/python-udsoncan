from udsoncan import DataIdentifier, Routine, Units
from test.UdsTest import UdsTest

class TestDefinitions(UdsTest):
    def test_data_identifier_name_from_id(self):
        for i in range(0x10000):
            name = DataIdentifier.name_from_id(i)
            self.assertTrue(isinstance(name, str))

    def test_routine_name_from_id(self):
        for i in range(0x10000):
            name = Routine.name_from_id(i)
            self.assertTrue(isinstance(name, str))

    def test_units_have_all_ids(self):
        # A name used twice in the class would hide one of the units
        ids = [unit.id for unit in vars(Units).values() if isinstance(unit, Units.Unit)]
        self.assertEqual(sorted(ids), list(range(0x00, 0x3F)) + list(range(0x50, 0x5A)))
        self.assertEqual(Units.horse_metric.id, 0x22)
        self.assertEqual(Units.horse.id, 0x23)
        self.assertEqual(Units.gallon_british.id, 0x2C)
        self.assertEqual(Units.gallon.id, 0x2D)

