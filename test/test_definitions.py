from udsoncan import DataIdentifier, Dtc, Routine, Units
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


    def test_all_functional_system_groups(self):
        # ISO-27145-3: 0xFF means all functional system groups, and
        # ReadDTCInformation already accepts it (see #276).
        self.assertEqual(Dtc.FunctionalGroupIdentifiers.ALL_FUNCTIONAL_SYSTEM_GROUPS, 0xFF)
