"""Test paketi: kullanıcının gerçek profil dosyalarına yazma yok."""
import os
import tempfile

# T69: uyanıklık hafızası üretim girişlerinde (`gui._start_work_mail`, `main.main`)
# diskten yüklenir. Testler bu kancaları da çalıştırdığı için gerçek
# `~/.jarvis/awareness-state.json` dosyasına yazılmasın: yol geçici klasöre çekilir.
# Testler kendi geçici yollarını `JARVIS_AWARENESS_STATE` ile verebilir.
os.environ.setdefault(
    "JARVIS_AWARENESS_STATE",
    os.path.join(tempfile.mkdtemp(prefix="jarvis-test-awareness-"), "awareness-state.json"),
)
