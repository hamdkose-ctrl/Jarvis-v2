"""Mascot dock işler paneli kullanıcı bağlamını kurmalı (T53)."""
import contextvars
import queue
import unittest
from types import SimpleNamespace

from modules import llm, mascot_dock


class MascotIsBaglami(unittest.TestCase):
    def setUp(self):
        self.profile = SimpleNamespace(slug="hamdi")
        self.runtime = SimpleNamespace(
            _p=lambda: self.profile,
            _bridge_profile=contextvars.ContextVar("test_mascot_profile"),
            engine=SimpleNamespace(pc_profile=lambda: self.profile),
        )
        self.fake = SimpleNamespace(runtime=self.runtime, owner="hamdi", generation=1,
                                    local=queue.Queue())
        # Diğer mascot testleri ana iş parçacığında bağlam bırakabiliyor; kendi
        # temiz bağlamımızı kurup sonra geri veriyoruz (test sırasından bağımsız).
        self._temiz = llm._key_context.set(None)

    def tearDown(self):
        llm._key_context.reset(self._temiz)

    def test_work_kullanici_baglamini_kurar(self):
        gorulen = {}

        def isler():
            gorulen["anahtar"] = llm._key_context.get()
            gorulen["profil"] = self.runtime._bridge_profile.get().slug
            return []

        mascot_dock.MascotDock._run(self.fake, "jobs", isler)
        etiket, slug, _nesil, _cb, sonuc, hata = self.fake.local.get(timeout=5)
        self.assertEqual((etiket, slug, sonuc, hata), ("jobs", "hamdi", [], None))
        self.assertEqual(gorulen["anahtar"], "hamdi")
        self.assertEqual(gorulen["profil"], "hamdi")

    def test_hata_yolunda_baglam_sifirlanir(self):
        def patlar():
            raise ValueError("Etkin kullanıcı değişti.")

        mascot_dock.MascotDock._run(self.fake, "jobs", patlar)
        *_once, hata = self.fake.local.get(timeout=5)
        self.assertEqual(hata, "Etkin kullanıcı değişti.")
        self.assertIsNone(llm._key_context.get())


if __name__ == '__main__':
    unittest.main()
