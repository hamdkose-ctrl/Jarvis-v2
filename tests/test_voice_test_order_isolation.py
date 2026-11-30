"""Ses testleri sys.modules['config'] durumunu temiz bırakmalı (T90).

`test_voice_mic_while_working` sahte config modülünü geri koymadan siliyordu; aynı koşuda
sonra gelen `test_local_stt` gerçek modül yerine kalan/eski modülü görüp kırmızı düşüyordu.
Tek başına iki modül de yeşildi. Bu dosya sırayı tek testte yeniden üretir.
"""
import unittest


class VoiceTestOrderIsolationTests(unittest.TestCase):
    def test_boom_config_test_leaves_real_module_for_local_stt(self):
        from test_local_stt import LocalSttTests
        from test_voice_mic_while_working import MicWhileWorkingTests

        suite = unittest.TestSuite([
            MicWhileWorkingTests('test_unreadable_settings_keep_the_microphone_open'),
            LocalSttTests('test_manual_local_session_never_opens_the_background_wake_listener'),
        ])
        sonuc = unittest.TestResult()
        suite.run(sonuc)
        kirik = [testo.id() for testo, _ in sonuc.failures + sonuc.errors]
        self.assertEqual(kirik, [], f'sıra bağımlı kırılma: {kirik}')


if __name__ == '__main__':
    unittest.main()
