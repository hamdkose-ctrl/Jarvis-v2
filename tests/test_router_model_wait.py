"""The retired route door must not be exported by the runtime."""
import unittest

from modules import engine_runtime



class RetiredRouteWaitTests(unittest.TestCase):
    def test_the_engine_exports_no_route_door_to_wait_on(self):
        self.assertNotIn("route", engine_runtime._HANDLERS["engine_tools"])
        self.assertNotIn("intent_router", engine_runtime._DEPENDENCIES)

if __name__ == "__main__":
    unittest.main()
