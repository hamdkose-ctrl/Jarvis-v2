"""Hava durumu dış çağrıları tek egress karar noktasından geçer."""
import unittest
from unittest.mock import patch

from modules import weather


class _Json:
    def __init__(self, data):
        self._data = data

    def json(self):
        return self._data


class WeatherEgressTests(unittest.TestCase):
    def test_geocode_uses_search_gate_with_explicit_consent(self):
        with patch.object(weather, "_cached", return_value=None), \
             patch.object(weather.egress_gate, "require_search") as gate, \
             patch.object(weather.requests, "get",
                          return_value=_Json({"results": [{"name": "İzmir",
                                                           "latitude": 38.4,
                                                           "longitude": 27.1}]})) as get:
            result = weather.geocode("İzmir")
        self.assertEqual(result, ("İzmir", 38.4, 27.1))
        gate.assert_called_once()
        self.assertEqual(gate.call_args.args[0], "İzmir")
        self.assertEqual(gate.call_args.kwargs["provider"], "geocoding-api.open-meteo.com")
        self.assertTrue(gate.call_args.kwargs["consent"])
        get.assert_called_once()

    def test_geocode_never_sends_a_secret_shaped_city(self):
        with patch.object(weather, "_cached", return_value=None), \
             patch.object(weather.requests, "get") as get:
            self.assertIsNone(weather.geocode("token: abc123XYZ789"))
        get.assert_not_called()

    def test_forecast_marks_coordinates_private_and_asks_gate(self):
        with patch.object(weather.egress_gate, "require") as gate, \
             patch.object(weather.requests, "get", return_value=_Json({"current": {}})) as get:
            weather.forecast(38.4, 27.1)
        gate.assert_called_once()
        self.assertEqual(gate.call_args.kwargs["data_class"], weather.egress_gate.PRIVATE)
        self.assertTrue(gate.call_args.kwargs["permission"])
        get.assert_called_once()


if __name__ == "__main__":
    unittest.main()
