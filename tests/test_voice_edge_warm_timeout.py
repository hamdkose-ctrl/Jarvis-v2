"""T106: sıcak Edge bağlantısı süre aşımı ERROR değil.

Canlı (1 Aralık 2026, 13:48 ve 14:20): her açılışta
"İşlem başarısız: modules/voice_edge_warm.py:run; TimeoutError" yazıyordu. Sıcak bağlantı
isteğe bağlıdır; süre aşımında ses yolu bugünkü edge_tts yoluna düşer. Beklenen bu durum
ERROR/arıza sayılmamalı; gerçek iş parçacığı hataları sayılmaya devam eder.
"""
import threading
import unittest
from unittest import mock

from modules import voice_edge_warm as warm


class WarmTimeoutTest(unittest.TestCase):

    def _warm(self, outcome):
        instance = warm._Warm()
        instance._ensure_loop = lambda: object()
        future = mock.Mock()
        future.result.side_effect = outcome
        patcher = mock.patch.object(warm.asyncio, "run_coroutine_threadsafe", return_value=future)
        return instance, future, patcher

    def test_timeout_sicak_yol_sessizce_atlanir(self):
        instance, future, patcher = self._warm(TimeoutError())
        with patcher, mock.patch.object(warm, "_record_failure") as record:
            self.assertIsNone(instance._run(mock.sentinel.coro, 0.01))
        record.assert_not_called()
        # İptal edilirse yarıda kesilen aiohttp oturumu açık kalıyor
        # ("Unclosed client session", canlı 14:45); gelecek çalışmaya bırakılır.
        future.cancel.assert_not_called()

    def test_diger_hata_ariza_olarak_kaydedilir(self):
        instance, _, patcher = self._warm(RuntimeError("soket kapandı"))
        with patcher, mock.patch.object(warm, "_record_failure") as record:
            self.assertIsNone(instance._run(mock.sentinel.coro, 0.01))
        record.assert_called_once_with("modules/voice_edge_warm.py:run")


if __name__ == "__main__":
    unittest.main()
