"""Exact-voice Edge TTS adapter owned by the single VoiceCoordinator.

This is not an independent speech loop: synthesis and playback run only in the
coordinator's dedicated worker, snapshot one immutable VoiceSpec per request and
cooperate with its cancellation Event. Edge voices are online, so the lane's
privacy gate refuses egress in local-only and hidden modes instead of
substituting another physical identity. No automatic download, no voice switch
on error, no forced thread kill. Real Windows speaker output is accepted
separately on the PC.
"""
from __future__ import annotations

import array
import asyncio
import ctypes
import io
import os
import shutil
import subprocess
import tempfile
import threading
import time
import wave
from pathlib import Path
from typing import Callable

from modules import egress_gate
from modules.diagnostics import record_failure as _record_failure
from modules.voice_core import VoiceSpec
from modules import mascot_audio_meter


class EdgeVoiceUnavailable(ValueError):
    """The selected exact Edge voice could not be produced; identity is kept."""


class EdgePlaybackStopUnconfirmed(OSError):
    """The device never confirmed the cut, so the stop is not a completed interrupt.

    Declared to the coordinator as a failed outcome (never `played` and never a
    user interrupt) so neither the receipt, the mic handoff nor the UI can claim
    silence that was not proven. The selected voice is not changed and no second
    player is opened.
    """

    speech_status = "failed"
    speech_reason = "VOICE_STOP_UNCONFIRMED"


# Modes that mean the speaker is not currently producing this alias's audio.
_SILENT_MODES = frozenset({"stopped", "paused", "notplaying"})


def _mci_send():
    return ctypes.windll.winmm.mciSendStringW


def _ffmpeg_exe():
    """Decoder used to turn Edge MP3 into PCM before playback.

    Measured on this PC for the same 7.08 s sentence:

    * MP3 through MCI ``mpegvideo``: ``play`` alone blocks **1.23 s** before any
      sound, then 7.27 s of playback (8.6 s total).
    * the same audio as PCM through MCI ``waveaudio``: ``play`` blocks **0.41 s**,
      then 7.21 s (7.7 s total).

    Decoding costs ~0.19 s and happens off the speech path (the chunk is already
    prefetched), so the user hears the first word ~0.8 s earlier and the gap
    between chunks shrinks. Returns None when no decoder is installed; the caller
    then keeps the MP3 path exactly as before.
    """
    found = shutil.which("ffmpeg")
    if found:
        return found
    fallback = Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "WinGet"
    if fallback.is_dir():
        for candidate in sorted(fallback.glob("**/bin/ffmpeg.exe")):
            if candidate.is_file():
                return str(candidate)
    return None


def _wave_length_ms(payload: bytes) -> float:
    """Duration of a PCM WAV payload in milliseconds; 0 for anything else."""
    try:
        with wave.open(io.BytesIO(payload), "rb") as handle:
            rate = handle.getframerate()
            frames = handle.getnframes()
            if rate > 0 and frames > 0:
                return frames / rate * 1000
    except (wave.Error, EOFError, OSError):
        return 0.0
    return 0.0


def _winsound():
    """waveOut tabanlı oynatıcı (yalnız Windows); yoksa None."""
    try:
        import winsound
    except ImportError:
        _record_failure("modules/voice_edge.py:winsound_import")
        return None
    return winsound


# Edge TTS kendi cevabına uzun sessizlikler koyuyor: aynı cevapta ölçüldü
# (21 Kasım) başta 0.42 sn, cümleler arasında 1.33 sn, sonda 1.08 sn — 11.42 sn'lik
# sesin 2.8 sn'si sessizlik. Kullanıcı bunu "aralarda fazla duruyor" diye duyuyor.
# Kırpma konuşmayı değiştirmez: yalnız -40 dB altındaki boşluklar, iç boşluk en çok
# 0.30 sn kalacak şekilde kısaltılır (baş/son tamamen alınır).
_endpoint: tuple[float, str] = (0.0, "")


def _output_endpoint() -> str:
    """Hangi hoparlöre çalındığını söyler; ses hızı aygıta göre değişiyor.

    Aynı makinede aynı cevap 1.03x (izole) ile 1.13x (canlı) arasında ölçüldü;
    farkın hoparlör/Bluetooth değişimi mi yoksa süreç mi olduğunu ayırt etmenin
    tek yolu cevabın hangi aygıta çalındığını kaydetmek. Sorgu 60 saniye
    önbelleklenir, çalma yoluna ek gecikme koymaz.
    """
    global _endpoint
    stamp, name = _endpoint
    now = time.monotonic()
    if name and now - stamp < 60.0:
        return name
    try:
        import sounddevice as sd
        name = str(sd.query_devices(kind="output").get("name") or "")[:48]
    except Exception:
        # Aygıt adı yalnız kanıt alanıdır; okunamazsa cevap yine çalınır.
        _record_failure("modules/voice_edge.py:endpoint")
        name = ""
    _endpoint = (now, name)
    return name


_SILENCE_TRIM = (
    "silenceremove=start_periods=1:start_duration=0:start_threshold=-45dB:detection=peak,"
    "silenceremove=stop_periods=-1:stop_duration=0.30:stop_threshold=-40dB:detection=peak,"
    "areverse,"
    "silenceremove=start_periods=1:start_duration=0:start_threshold=-45dB:detection=peak,"
    "areverse"
)


def _soft_tail(wav: bytes, fade_ms: float = 15.0, pad_ms: float = 50.0) -> bytes:
    """Son örneği sıfıra indir ve kısa kuyruk ekle.

    Kırpma sınırı konuşmanın ortasına denk gelirse dalga sıfırdan kopuyor ve
    hoparlörde tık duyuluyor (ölçüm: son örnek 186, son 50 ms rms 311). 15 ms
    yumuşak iniş + 50 ms sessizlik bunu duyulmaz kılar.
    """
    import array
    with wave.open(io.BytesIO(wav), "rb") as reader:
        rate, channels, width = reader.getframerate(), reader.getnchannels(), reader.getsampwidth()
        if width != 2:
            return wav
        pcm = array.array("h")
        pcm.frombytes(reader.readframes(reader.getnframes()))
    if not pcm:
        return wav
    kare = max(channels, 1)
    fade = min(len(pcm) // kare, int(rate * fade_ms / 1000)) * kare
    for step in range(fade // kare):
        olcek = 1.0 - (step + 1) / (fade // kare)
        son = len(pcm) - fade + step * kare
        for kanal in range(kare):
            pcm[son + kanal] = int(pcm[son + kanal] * olcek)
    pad = int(rate * pad_ms / 1000) * kare
    pcm.extend(array.array("h", bytes(pad * 2)))
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as writer:
        writer.setnchannels(channels)
        writer.setsampwidth(2)
        writer.setframerate(rate)
        writer.writeframes(pcm.tobytes())
    return buffer.getvalue()


def _mp3_to_wave(audio: bytes, decoder: str, timeout: float = 20.0) -> bytes:
    """Decode one MP3 to a self-contained PCM WAV; any failure keeps the MP3 path."""
    folder = tempfile.mkdtemp(prefix="jarvis_edge_")
    source = os.path.join(folder, "speech.mp3")
    target = os.path.join(folder, "speech.wav")
    try:
        with open(source, "wb") as handle:
            handle.write(audio)
        for chain in (_SILENCE_TRIM, None):
            args = [decoder, "-v", "error", "-nostdin", "-y", "-i", source]
            if chain:
                args += ["-af", chain]
            args += ["-ac", "1", "-ar", "48000", "-f", "wav", target]
            completed = subprocess.run(args, capture_output=True, timeout=timeout, check=False)
            if not completed.returncode and os.path.isfile(target) and os.path.getsize(target) > 44:
                with open(target, "rb") as handle:
                    ham = handle.read()
                return _soft_tail(ham) if chain else ham
        # Kırpma da düz çözme de başarısızsa MP3 yolu korunur; sessizlik kırpılamadı
        # diye cevabı kaybetmek yanlış olur.
        _record_failure("modules/voice_edge.py:decode")
        return b""
    except (OSError, subprocess.SubprocessError):
        _record_failure("modules/voice_edge.py:decode_error")
        return b""
    finally:
        for path in (source, target):
            try:
                os.remove(path)
            except OSError:
                pass
        try:
            os.rmdir(folder)
        except OSError:
            pass


# --- Cümle tonu -----------------------------------------------------------
# Ölçüm (21 Kasım): aynı cevabın perde hareketi 4.6 yarım ton, buna rağmen
# kullanıcı "ses robot gibi, duyguyu vermiyor" diyor; sebep düzlük değil,
# her cümlenin aynı melodiyle okunması. Edge'in duygu stili yok (özel SSML
# reddediliyor), Gemini'nin ücretsiz sesi günde 10 istek. Kalan ücretsiz ve
# kotasız yol: cümlenin kendi noktalamasından gelen ölçülü ton.
#
# Kural saftır — ağ, saat, rastgelelik yok. Aynı metin her zaman aynı çifti
# verir; yoksa "ton" adı altında tahmin dağıtılmış olurdu.
_PITCH_LIMIT = 50      # Hz; Edge'in kabul ettiği aralığın güvenli içi
_RATE_LIMIT = 40       # %, VoiceSpec'in sözleşme sınırı
_LONG_SENTENCE = 120   # karakter; bundan uzunu bir nefeste bitmiyor


def _clamp(value: int, low: int, high: int) -> int:
    return low if value < low else high if value > high else value


def prosody(text: str, speaking_rate: int = 0) -> tuple[int, int]:
    """Cümlenin tonu: (hız %, perde Hz). Kullanıcının hız tercihi tabandır.

    Perde BİLEREK hiç oynatılmıyor. Ölçüldü ve dinlendi (21 Kasım): erkek sesini
    yukarı çekmek (+12/+16 Hz) konuşmayı canlandırmıyor, tınıyı bozuyor —
    kullanıcı "gay gibi konuşuyor" dedi. Ayrıca cümle bazında perde oynatmak aynı
    cevabın içinde sesin değişmesi gibi duyuluyor (ilk cümle düz, sonrakiler
    yüksek). Canlılık tempodan gelir: ünlem biraz hızlı, soru hafif oturur, uzun
    cümle acele etmez. Tempo tınıyı değiştirmez, bu yüzden kimlik sabit kalır.
    """
    if not isinstance(text, str) or not text.strip():
        return 0, 0
    body = text.strip()
    rate = 0
    if body.endswith("?"):
        rate = -2                     # soru sonunda hafifçe oturur
    elif body.endswith("!"):
        rate = 8                      # ünlem daha canlı
    elif len(body) > _LONG_SENTENCE:
        rate = -3                     # uzun cümle acele etmez
    base = speaking_rate if isinstance(speaking_rate, int) else 0
    return (_clamp(base + rate, -_RATE_LIMIT, _RATE_LIMIT), 0)


def prosody_ssml(rate: int, pitch: int) -> tuple[str, str]:
    """Edge'in beklediği metin biçimi: '+6%', '+8Hz'."""
    return f"{_clamp(rate, -_RATE_LIMIT, _RATE_LIMIT):+d}%", f"{_clamp(pitch, -_PITCH_LIMIT, _PITCH_LIMIT):+d}Hz"


def _warm_audio(name: str, text: str, rate: str, pitch: str) -> bytes:
    """Sıcak bağlantıdan üretim; bayatsa bir kez tazeleyip yeniden dener.

    Canlı ölçüm: sıcak bağlantı bayatladığında cevap doğrudan soğuk yola
    düşüyordu (sentez 2.200-3.200 ms, kullanıcı "bazen geç başlıyor" diyor).
    Yeni bağlantı açmak soğuk yoldan hızlı: ~1.3 sn'ye karşı ~2.2 sn.
    """
    import logging as _lg
    try:
        from modules import voice_edge_warm
        out = voice_edge_warm.synthesize(text, name, rate, pitch)
        if not out:
            try:
                voice_edge_warm.prewarm()
                out = voice_edge_warm.synthesize(text, name, rate, pitch)
            except Exception:
                _record_failure("modules/voice_edge.py:warm_retry")
                out = b""
        _lg.getLogger("jarvis").info(
            "voice_warm %s chars=%d", "hit" if out else "miss", len(text))
        return out or b""
    except egress_gate.EgressDenied as exc:
        raise EdgeVoiceUnavailable("Edge speech blocked by privacy policy.") from exc
    except Exception:
        _record_failure("modules/voice_edge.py:warm")
        return b""


def _wave_pcm(wav: bytes) -> tuple[int, int, bytes]:
    """WAV'dan (rate, kanal, PCM) çıkar."""
    with wave.open(io.BytesIO(wav), "rb") as reader:
        return reader.getframerate(), reader.getnchannels(), reader.readframes(reader.getnframes())


class PcmSink:
    """Cevap boyunca açık kalan tek çıkış akışı.

    Canlı ölçüm (22 Kasım): winsound parça başına cihazı yeniden açıyordu;
    kısa cümlede çalma/ses oranı 1.27'ye çıkıyor, cümle ekleri duyulur boşluk
    bırakıyordu. Tek akışta cümleler kesintisiz birleşir ve cihazın sesi
    tükettiği an PortAudio'nun kendi bayrağıyla ölçülür.
    """

    def __init__(self, *, latency: float = 0.35, frames_per_write: int = 1024,
                 idle_seconds: float = 25.0, join_silence_ms: float = 120.0,
                 device=None):
        self.device = device
        self.latency = latency
        self.frames_per_write = frames_per_write
        self.idle_seconds = idle_seconds
        # Cümle sonundaki sessizlik kırpıldığı için iki cümle sıfır boşlukla
        # birleşiyordu; kullanıcı bunu 'çok ufak takılma' olarak duydu. Doğal
        # nefes payı: 120 ms.
        self.join_silence_ms = max(0.0, join_silence_ms)
        self._last_end = 0.0
        self._lock = threading.Lock()
        self._stream = None
        self._rate = 0
        self._channels = 0
        self._job: dict | None = None
        self._finished = threading.Event()
        self._underflows = 0
        self._timer = None

    def _callback(self, outdata, frames, time_info, status) -> None:
        # Tek atomik iş referansı: play() yeni işi tek atamayla yayınlar, callback
        # yalnız o işin içindeki sözlüğü günceller. Canlı hata (01:41): callback
        # ile play() aynı alanlara yarım yazdı, cevabın başı bozuk çıktı.
        job = self._job
        if job is None:
            outdata[:] = bytes(len(outdata))
            return
        if status is not None and getattr(status, "output_underflow", False):
            self._underflows += 1
        cancel = job.get("cancel")
        if cancel is not None and cancel.is_set():
            self._job = None
            self._finished.set()
            outdata[:] = bytes(len(outdata))
            return
        step = max(frames, 1) * self._channels * 2
        pos = job["pos"]
        pcm = job["pcm"]
        chunk = pcm[pos:pos + step]
        if chunk:
            outdata[:len(chunk)] = chunk
            job["pos"] = pos + len(chunk)
            mascot_audio_meter.observe(chunk, frames, self._rate, time_info, cancel)
        if len(chunk) < step:
            outdata[len(chunk):] = bytes(step - len(chunk))
            self._job = None
            self._finished.set()
        baslatan = job.get("on_start")
        if baslatan is not None:
            job["on_start"] = None
            threading.Thread(target=baslatan, name="jarvis-voice-start", daemon=True).start()

    def _open(self, rate: int, channels: int) -> float:
        import sounddevice as sd
        self.close()
        basladi = time.monotonic()
        self._stream = sd.RawOutputStream(samplerate=rate, channels=channels, dtype="int16",
                                          latency=self.latency, blocksize=self.frames_per_write,
                                          device=self.device, callback=self._callback)
        self._stream.start()
        self._rate, self._channels = rate, channels
        return (time.monotonic() - basladi) * 1000

    def play(self, wav: bytes, cancel: threading.Event, on_start) -> dict:
        rate, channels, pcm = _wave_pcm(wav)
        if not pcm or not any(pcm):
            raise OSError("Edge audio is empty.")
        # Nefes payı yalnız AYNI cevabın cümleleri arasına girer: yeni cevabın
        # ilk kelimesi 120 ms gecikmesin (canlı: tur başında oran 1.07-1.08).
        devam = self._last_end and (time.monotonic() - self._last_end) < 2.0
        if devam and self.join_silence_ms:
            sessiz_kare = int(rate * self.join_silence_ms / 1000)
            pcm = bytes(sessiz_kare * channels * 2) + pcm
        with self._lock:
            open_ms = 0.0
            if self._stream is None or (rate, channels) != (self._rate, self._channels):
                open_ms = self._open(rate, channels)
            self._underflows = 0
            self._finished.clear()
            self._job = {"pcm": pcm, "pos": 0, "cancel": cancel, "on_start": on_start}
            self._touch()
        basladi = time.monotonic()
        audio_ms = len(pcm) / (channels * 2) / max(rate, 1) * 1000
        tamam = self._finished.wait(timeout=audio_ms / 1000 + 3.0)
        gecen = (time.monotonic() - basladi) * 1000
        with self._lock:
            if not tamam:
                # Akış beklenmedik şekilde durdu: cihazı bırak, sonraki cümle
                # yeniden açsın. Sessiz kalmaktansa yeniden açmak doğrudur.
                _record_failure("modules/voice_edge.py:sink_timeout")
                self._job = None
                self.close()
            else:
                self._last_end = time.monotonic()
                self._touch()
        timing = {"open_ms": open_ms, "wait_ms": gecen, "audio_ms": audio_ms,
                  "underruns": self._underflows}
        if tamam and audio_ms:
            timing["ratio"] = gecen / audio_ms
        return timing

    def _touch(self) -> None:
        # Boşta kapatma yalnız çalma BİTMİŞSE kurulur. Canlı hata: zamanlayıcı
        # 4 sn'de bir çalma sürerken akışı kapatıyordu; ses ortada kesiliyor ve
        # çalma süresi ses + 3.000 ms (zaman aşımı) olarak görünüyordu.
        if self._timer is not None:
            self._timer.cancel()
            self._timer = None
        if self._job is not None:
            return
        self._timer = threading.Timer(self.idle_seconds, self._idle_close)
        self._timer.daemon = True
        self._timer.start()

    def _idle_close(self) -> None:
        with self._lock:
            if self._job is not None:
                return
            self.close()

    def close(self) -> None:
        if self._timer is not None:
            self._timer.cancel()
            self._timer = None
        stream, self._stream = self._stream, None
        self._rate = self._channels = 0
        if stream is not None:
            try:
                stream.stop()
                stream.close()
            except Exception:
                _record_failure("modules/voice_edge.py:sink_close")


class EdgeSynthesizer:
    """Produce MP3 bytes for one exact Edge voice, never changing the identity.

    The online stream is bounded by a synthesis deadline so a hung service cannot
    stick the single output worker (and thus the mic handoff) forever; expiry is a
    typed failure that keeps the selected identity, never a substitute voice.
    """

    def __init__(self, timeout_seconds: float = 45.0):
        if not 0 < timeout_seconds <= 180:
            raise ValueError("Edge synthesis timeout outside accepted limits.")
        self.timeout_seconds = timeout_seconds

    def __call__(self, voice: VoiceSpec, text: str, cancel: threading.Event) -> bytes:
        if voice.backend != "edge":
            raise EdgeVoiceUnavailable("Edge adapter requires an edge voice spec.")
        if cancel.is_set():
            return b""
        name = voice.asset_id
        if not isinstance(name, str) or not name.strip():
            raise EdgeVoiceUnavailable("Edge voice asset id is missing.")
        rate, pitch = prosody_ssml(*prosody(text, voice.speaking_rate))
        warmed = _warm_audio(name, text, rate, pitch)
        if warmed:
            return warmed
        try:
            return asyncio.run(asyncio.wait_for(
                self._stream(name, text, rate, pitch, cancel), timeout=self.timeout_seconds))
        except EdgeVoiceUnavailable:
            raise
        except egress_gate.EgressDenied as exc:
            raise EdgeVoiceUnavailable("Edge speech blocked by privacy policy.") from exc
        except asyncio.TimeoutError as exc:
            _record_failure("modules/voice_edge.py:timeout")
            raise EdgeVoiceUnavailable("Edge speech service timed out.") from exc
        except Exception as exc:
            _record_failure("modules/voice_edge.py:synthesize")
            raise EdgeVoiceUnavailable("Edge speech service unavailable.") from exc


    async def _stream(self, name: str, text: str, rate: str, pitch: str,
                      cancel: threading.Event) -> bytes:
        """Collect one exact Edge voice's MP3, cancellable even while awaiting data.

        The provider coroutine is raced against a cheap cooperative poller for
        EVERY wait — before the first audio byte and between parts — so a Sus or
        user switch frees the single output worker within one poll interval, not
        only when the next chunk happens to arrive. Cancelling the in-flight
        ``__anext__`` throws GeneratorExit into the provider, which runs the
        stream's own teardown, so no asyncio task or socket is orphaned and no
        audio gathered after the stop signal is returned. The already-submitted
        remote request is not claimed to stop or stop billing instantly on the
        server: only local consumption and the physical output worker are bounded.
        """
        from modules.voice_edge_warm import EDGE_DESTINATION
        egress_gate.require(
            destination=EDGE_DESTINATION,
            purpose="Edge TTS sentezi",
            operation=egress_gate.MESSAGE_SEND,
            data_class=egress_gate.CONVERSATION,
            body=text,
            permission=True,
        )
        import edge_tts

        stream = edge_tts.Communicate(text, name, rate=rate, pitch=pitch).stream()
        chunks: list[bytes] = []
        while True:
            next_part = asyncio.ensure_future(stream.__anext__())
            stop_watcher = asyncio.ensure_future(self._await_cancel(cancel))
            _, pending = await asyncio.wait(
                {next_part, stop_watcher}, return_when=asyncio.FIRST_COMPLETED)
            # Retire the losing task first. Cancelling an in-flight __anext__
            # throws GeneratorExit, which unwinds and closes the provider stream
            # through its own teardown; cancelling the idle poller is trivial.
            # Either way no task is left dangling on the next await.
            for task in pending:
                task.cancel()
            if pending:
                await asyncio.gather(*pending, return_exceptions=True)
            if cancel.is_set():
                return b""                   # interrupted: nothing after here is audible
            try:
                part = next_part.result()    # provider errors propagate to the caller
            except StopAsyncIteration:
                break
            if part.get("type") == "audio" and part.get("data"):
                chunks.append(part["data"])
        return b"".join(chunks)

    @staticmethod
    async def _await_cancel(cancel: threading.Event, poll_seconds: float = 0.02) -> None:
        """Cooperative waiter that completes as soon as the stop signal is raised."""
        while not cancel.is_set():
            await asyncio.sleep(poll_seconds)


class EdgePlayer:
    """Play one MP3 through Windows MCI, reporting the real playback boundary.

    Only the coordinator worker calls this, so one fixed MCI alias is owned by a
    single playback at a time. Cancellation stops MCI and the silence is then read
    back from the device; an unconfirmed cut is a typed failure, never a completed
    interrupt. The temporary file is always removed and no second player is
    opened. A playback that never started is a typed failure, never a success
    receipt.
    """

    def __init__(self, poll_seconds: float = 0.02, grace_seconds: float = 1.0,
                 wait_seconds: float = 120.0, stop_verify_seconds: float = 1.0):
        if (not 0 <= poll_seconds <= 0.5 or not 0 <= grace_seconds <= 10
                or not 0 < wait_seconds <= 300 or not 0 <= stop_verify_seconds <= 10):
            raise ValueError("Edge player bounds are outside accepted limits.")
        self._poll = poll_seconds
        self._grace = grace_seconds
        self._wait_seconds = wait_seconds
        self._stop_verify = stop_verify_seconds
        # The last real playback boundary durations, for the caller's receipt.
        # Without them a "stuttering voice" cannot be split into device open,
        # player wait or synthesis, so every fix is a guess.
        self.last_timing: dict[str, object] = {}
        self._pcm_sink = None

    def _sink(self) -> PcmSink:
        if self._pcm_sink is None:
            self._pcm_sink = PcmSink()
        return self._pcm_sink

    def _sink_enabled(self) -> bool:
        try:
            import sounddevice  # noqa: F401
        except Exception:
            _record_failure("modules/voice_edge.py:sounddevice_probe")
            return False
        return True

    def close(self) -> None:
        sink, self._pcm_sink = self._pcm_sink, None
        if sink is not None:
            sink.close()

    def __call__(self, audio: bytes, cancel: threading.Event, on_start: Callable[[], None]) -> None:
        if cancel.is_set():
            return
        if not isinstance(audio, bytes) or not audio:
            raise OSError("Edge audio is empty.")
        mci = _mci_send()
        path = None
        opened = False
        suffix = ".mp3"
        device_type = "mpegvideo"
        payload = audio
        decoder = _ffmpeg_exe()
        if decoder:
            wave_bytes = _mp3_to_wave(audio, decoder)
            if wave_bytes:
                payload = wave_bytes
                suffix = ".wav"
                device_type = "waveaudio"
        # Tek akış: cümle başına cihaz açılmaz (canlı: kısa cümlede ratio 1.27).
        if suffix == ".wav" and self._sink_enabled():
            sink = self._sink()
            timing = sink.play(payload, cancel, on_start)
            timing["out"] = _output_endpoint()
            self.last_timing = timing
            return
        # waveOut is clocked by the device, so CPU load cannot stretch it the way it
        # stretches MCI's sequencer: live turns measured 1.6-2.0x while an isolated
        # harness on the same WAV measured 1.02x (21 Kasım 09:57-10:06).
        if suffix == ".wav" and _winsound() is not None:
            fd, path = tempfile.mkstemp(suffix=".wav", prefix="jarvis_voice_")
            with os.fdopen(fd, "wb") as handle:
                handle.write(payload)
            try:
                self._play_wave(path, cancel, on_start)
                length_ms = _wave_length_ms(payload)
                if length_ms:
                    self.last_timing["audio_ms"] = length_ms
                    self.last_timing["ratio"] = self.last_timing["wait_ms"] / length_ms
            finally:
                try:
                    os.remove(path)
                except OSError:
                    pass
            return
        try:
            fd, path = tempfile.mkstemp(suffix=suffix, prefix="jarvis_voice_")
            with os.fdopen(fd, "wb") as handle:
                handle.write(payload)
            mci("close jarvis_tts", None, 0, 0)  # best-effort stale alias cleanup
            opened_at = time.monotonic()
            code = mci(f'open "{path}" type {device_type} alias jarvis_tts', None, 0, 0)
            if code:
                raise OSError(f"Windows ses çalma başlatılamadı (MCI hata kodu: {code}).")
            opened = True
            open_ms = (time.monotonic() - opened_at) * 1000
            code = mci("play jarvis_tts", None, 0, 0)
            if code:
                raise OSError(f"Windows ses oynatma başarısız (MCI hata kodu: {code}).")
            wait_at = time.monotonic()
            self._wait(mci, cancel, on_start)
            self.last_timing = {"open_ms": open_ms,
                                "wait_ms": (time.monotonic() - wait_at) * 1000,
                                "out": _output_endpoint()}
            length_ms = _wave_length_ms(payload)
            if length_ms:
                # The file's own length is the only honest denominator: without it
                # "slow playback" is a guess about how long this answer should last.
                self.last_timing["audio_ms"] = length_ms
                self.last_timing["ratio"] = self.last_timing["wait_ms"] / length_ms
        finally:
            if opened:
                # A refused close leaves the alias allocated; the next open's
                # best-effort close reclaims it. Recorded as a device fault, never
                # rewritten into the outcome of audio that already played.
                if mci("close jarvis_tts", None, 0, 0):
                    _record_failure("modules/voice_edge.py:mci_close")
            if path:
                try:
                    os.remove(path)
                except OSError:
                    pass

    def _play_wave(self, path: str, cancel: threading.Event, on_start: Callable[[], None]) -> None:
        """Play one WAV on the device clock; a stop request must really stop it.

        The same truth rules as the MCI path: "finished" only after the player
        reported the end, and a stop that cannot be confirmed raises instead of
        claiming a clean interruption.
        """
        winsound = _winsound()
        if winsound is None:
            raise OSError("Windows ses oynatıcısı bulunamadı.")
        done = threading.Event()
        error: list[BaseException] = []

        def runner() -> None:
            try:
                winsound.PlaySound(path, winsound.SND_FILENAME)
            except BaseException as exc:          # noqa: BLE001 - player boundary
                error.append(exc)
            finally:
                done.set()

        thread = threading.Thread(target=runner, name="jarvis-wav-out", daemon=True)
        opened_at = time.monotonic()
        thread.start()
        on_start()
        while not done.wait(self._poll):
            if cancel.is_set():
                winsound.PlaySound(None, winsound.SND_PURGE)
                if not done.wait(2.0):
                    _record_failure("modules/voice_edge.py:wave_stop")
                    raise EdgePlaybackStopUnconfirmed("Windows ses kesintisi doğrulanamadı.")
                break
        self.last_timing = {"open_ms": (time.monotonic() - opened_at) * 1000,
                            "wait_ms": (time.monotonic() - opened_at) * 1000}
        if error:
            _record_failure("modules/voice_edge.py:wave_play")
            raise OSError(f"Windows ses oynatma başarısız: {type(error[0]).__name__}.")

    def _wait(self, mci, cancel: threading.Event, on_start: Callable[[], None]) -> str:
        """Return only a real outcome; anything else raises instead of claiming speech.

        "finished" means MCI confirmed ``playing`` and then confirmed it ended,
        and "interrupted" means the stop signal was honored. Both of those are
        truthful terminal states. Everything else raises: an alias that never
        reported ``playing`` produced no audio at all, an unreadable status leaves
        the outcome unknown, and a wait that runs out never saw an end. Returning
        normally in those cases would let the coordinator file a played receipt
        for speech the user never heard, which is exactly the false success this
        boundary exists to prevent. Even on the failure paths this proves only
        that MCI reported the mode, not that a human heard sound.
        """
        started = False
        grace = time.monotonic() + self._grace
        deadline = time.monotonic() + self._wait_seconds
        while not cancel.is_set():
            mode = self._mode(mci)
            if mode is None:
                _record_failure("modules/voice_edge.py:mci_status")
                raise OSError("Windows ses oynatma durumu okunamadı (MCI).")
            if mode == "playing":
                if not started:
                    started = True
                    # MCI confirmed real playback; this is the player boundary,
                    # not proof that a human heard sound.
                    on_start()
            elif mode == "stopped":
                if started:
                    return "finished"
                if time.monotonic() > grace:
                    # A short grace window lets the device open, then a still
                    # unstarted stream is a failure rather than silent success.
                    _record_failure("modules/voice_edge.py:playback_not_started")
                    raise OSError("Windows ses oynatma başlamadı (MCI).")
            if time.monotonic() >= deadline:
                _record_failure("modules/voice_edge.py:playback_wait")
                raise OSError("Windows ses oynatma tamamlanmadan zaman aşımına uğradı.")
            time.sleep(self._poll)
        # Only a stop signal can leave the loop without a terminal mode, so this
        # is the cooperative interrupt path: never a played, never a silent success.
        code = mci("stop jarvis_tts", None, 0, 0)
        if not self._cut_confirmed(mci):
            _record_failure("modules/voice_edge.py:playback_stop")
            raise EdgePlaybackStopUnconfirmed(
                f"Windows ses kesintisi doğrulanamadı (MCI hata kodu: {code}).")
        return "interrupted"

    def _cut_confirmed(self, mci) -> bool:
        """Bounded, device-read proof that the stopped alias really went silent.

        A zero return code only says winmm accepted the stop request; a driver
        that ignores it still reports ``playing``, and a device that stops
        answering at all yields an unreadable mode. Both are unknown, so the cut
        stays unconfirmed instead of becoming a completed interrupt the mic
        handoff could safely run against. The wait is bounded and happens in the
        single output worker: it holds no Core lock, never blocks the queue and
        cancels no GoalState or work item.
        """
        deadline = time.monotonic() + self._stop_verify
        while True:
            mode = self._mode(mci)
            if mode in _SILENT_MODES:
                return True
            if time.monotonic() >= deadline:
                return False
            time.sleep(self._poll)

    @staticmethod
    def _mode(mci) -> str | None:
        """Current MCI mode, or None when the status command itself is unusable.

        An empty buffer and a non-zero return code both mean "unknown"; they are
        never collapsed into "stopped", which would read as a finished playback.
        """
        buffer = ctypes.create_unicode_buffer(128)
        if mci("status jarvis_tts mode", buffer, 128, 0):
            return None
        return buffer.value.strip().lower() or None