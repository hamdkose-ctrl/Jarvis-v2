"""EngineContext kullanan testler için ortak kök-logger temizliği (T91).

EngineContext, gerçek uygulamada bilinçli olarak `DATA_DIR/jarvis.log` tutucusunu kök
logger'a takar. Testte DATA_DIR geçici klasör olduğu için tutucu kapatılmazsa Windows
geçici klasörü silemez (WinError 32). Her test kendi `before` anlık görüntüsünü alır:

    before = logging.getLogger().handlers[:]
    self.addCleanup(detach_new_log_handlers, before)
"""
import logging


def detach_new_log_handlers(before):
    """`before`den sonra kök logger'a eklenen tutucuları kapat ve kaldır."""
    root = logging.getLogger()
    for handler in list(root.handlers):
        if handler in before:
            continue
        root.removeHandler(handler)
        try:
            handler.close()
        except Exception:  # pragma: no cover - kapanış hatası kilidi büyütmesin
            pass

