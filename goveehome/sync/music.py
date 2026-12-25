"""Music sync: lights react to whatever the PC is playing.

Audio comes from what the computer plays (the monitor of the default output
on Linux, WASAPI loopback on Windows), through GStreamer. No microphone
involved, so it works with headphones too. macOS uses the soundcard package.
"""

from __future__ import annotations

import collections
import logging
from collections.abc import Callable
from dataclasses import dataclass

import numpy as np

from goveehome.sync import palettes
from goveehome.sync.engine import Source, SourceError

log = logging.getLogger(__name__)

RATE = 44100

FEELS = {"flowing": "Flowing", "jumpy": "Jumpy"}

MODES = {
    "spectrum": "Spectrum",
    "mirror": "Mirrored spectrum",
    "energy": "Energy",
    "pulse": "Beat pulse",
    "bass": "Bass glow",
    "rolling": "Rolling",
}

# kept for the CLI: palette ids and their names
PALETTES = {pid: label for pid, (label, _) in palettes.PALETTES.items()}
PALETTE_LABELS = PALETTES


class AudioCapture:
    """Reads mono float samples from what the computer plays, through GStreamer.

    Linux: the monitor of the default output (PulseAudio / PipeWire).
    Windows: WASAPI loopback of the default speakers.
    """

    label = "System audio"

    def __init__(self, device: str = "@DEFAULT_MONITOR@"):
        self.device = device
        self._pipeline = None
        self._sink = None

    def sources(self) -> list[str]:
        """GStreamer sources to try, best first."""
        import sys
        if sys.platform == "win32":
            return ["wasapi2src loopback=true low-latency=true",
                    "wasapisrc loopback=true low-latency=true"]
        return [f'pulsesrc device="{self.device}" client-name=GoveeHome '
                f"buffer-time=40000 latency-time=10000"]

    def open(self) -> None:
        import sys
        try:
            import gi
            gi.require_version("Gst", "1.0")
            from gi.repository import GLib, Gst
        except (ImportError, ValueError) as exc:
            raise SourceError("Music sync needs PyGObject and GStreamer") from exc
        Gst.init(None)
        tried = []
        for source in self.sources():
            element = source.split()[0]
            if Gst.ElementFactory.find(element) is None:
                tried.append(f"{element} is missing")
                continue
            desc = (f"{source} ! audioconvert ! audioresample ! "
                    f"audio/x-raw,format=F32LE,channels=1,rate={RATE} ! "
                    f"appsink name=sink max-buffers=64 drop=true sync=false")
            try:
                pipeline = Gst.parse_launch(desc)
            except GLib.Error as exc:
                tried.append(f"{element}: {exc}")
                continue
            if pipeline.set_state(Gst.State.PLAYING) == Gst.StateChangeReturn.FAILURE:
                tried.append(f"{element}: {_bus_error(pipeline) or 'could not start'}")
                pipeline.set_state(Gst.State.NULL)
                continue
            self._pipeline = pipeline
            self._sink = pipeline.get_by_name("sink")
            log.info("music sync records with %s", element)
            return
        if sys.platform != "win32" and tried == ["pulsesrc is missing"]:
            raise SourceError("Music sync needs the GStreamer PulseAudio plugin "
                              "(Fedora: gstreamer1-plugins-good)")
        raise SourceError("Could not record what the computer plays (" + "; ".join(tried) + ")")

    def read(self) -> np.ndarray:
        from gi.repository import Gst
        chunks = []
        timeout = 30 * Gst.MSECOND
        while True:
            sample = self._sink.emit("try-pull-sample", timeout)
            if sample is None:
                break
            buf = sample.get_buffer()
            chunks.append(np.frombuffer(buf.extract_dup(0, buf.get_size()), dtype=np.float32))
            timeout = 0
        if not chunks:
            message = _bus_error(self._pipeline)
            if message:
                raise SourceError(f"Audio capture failed: {message}")
            return np.zeros(0, dtype=np.float32)
        return np.concatenate(chunks)

    def close(self) -> None:
        if self._pipeline is not None:
            from gi.repository import Gst
            self._pipeline.set_state(Gst.State.NULL)
            self._pipeline = None


def _bus_error(pipeline) -> str | None:
    from gi.repository import Gst
    msg = pipeline.get_bus().pop_filtered(Gst.MessageType.ERROR) if pipeline else None
    if msg:
        err, _ = msg.parse_error()
        return err.message
    return None


class FirstWorkingCapture:
    """Tries several ways of recording and keeps the first that opens."""

    def __init__(self, factories):
        self._factories = list(factories)
        self._audio = None
        self.label = "System audio"

    def open(self) -> None:
        errors = []
        for factory in self._factories:
            audio = factory()
            try:
                audio.open()
            except SourceError as exc:
                errors.append(str(exc))
                continue
            self._audio = audio
            self.label = getattr(audio, "label", self.label)
            return
        raise SourceError(errors[-1] if len(errors) == 1 else " / ".join(errors))

    def read(self) -> np.ndarray:
        return self._audio.read()

    def close(self) -> None:
        if self._audio is not None:
            self._audio.close()
            self._audio = None


class SoundcardCapture:
    """Windows and macOS: the `soundcard` package.

    Windows records what the speakers play (WASAPI loopback), so it works like on
    Linux. macOS has no such thing built in: with BlackHole (a free virtual sound
    device) installed it's used, otherwise the microphone.
    """

    label = "System audio"

    def __init__(self):
        self._thread = None
        self._stop = None
        self._chunks: collections.deque = collections.deque(maxlen=64)
        self._error: str | None = None

    @staticmethod
    def pick_device():
        import sys
        if sys.platform == "win32":
            _system_dlls_for_cffi()
        import soundcard as sc
        if sys.platform == "win32":
            speaker = sc.default_speaker()
            return sc.get_microphone(id=str(speaker.name), include_loopback=True), "System audio"
        for mic in sc.all_microphones(include_loopback=True):
            if "blackhole" in mic.name.lower() or "loopback" in mic.name.lower():
                return mic, mic.name
        return sc.default_microphone(), "Microphone (install BlackHole for system audio)"

    def open(self) -> None:
        import threading
        try:
            device, self.label = self.pick_device()
        except ImportError as exc:
            raise SourceError("Music sync needs the 'soundcard' package") from exc
        except Exception as exc:
            raise SourceError(f"No audio device to listen to: {exc}") from exc
        self._stop = threading.Event()
        started = threading.Event()

        def run():
            try:
                _com_for_this_thread()
                with device.recorder(samplerate=RATE, channels=1, blocksize=512) as rec:
                    started.set()
                    while not self._stop.is_set():
                        data = rec.record(numframes=RATE // 50)
                        self._chunks.append(np.asarray(data, dtype=np.float32).reshape(-1))
            except Exception as exc:   # device unplugged, permission refused, ...
                self._error = f"Audio capture failed: {exc}"
            finally:
                started.set()
        self._thread = threading.Thread(target=run, name="audio", daemon=True)
        self._thread.start()
        started.wait(3)
        if self._error:
            raise SourceError(self._error)

    def read(self) -> np.ndarray:
        if self._error:
            raise SourceError(self._error)
        chunks = []
        while self._chunks:
            chunks.append(self._chunks.popleft())
        return np.concatenate(chunks) if chunks else np.zeros(0, dtype=np.float32)

    def close(self) -> None:
        if self._stop is not None:
            self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=2)
            self._thread = None


def _system_dlls_for_cffi() -> None:
    """soundcard opens 'ole32' by its bare name; look it up in System32 directly
    instead of searching PATH, which fails in some setups."""
    import os
    import cffi
    if getattr(cffi.FFI.dlopen, "_goveehome", False):
        return
    original = cffi.FFI.dlopen
    system = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32")

    def dlopen(self, name, flags=0):
        if isinstance(name, str) and not os.path.dirname(name):
            path = os.path.join(system, name if name.lower().endswith(".dll") else name + ".dll")
            if os.path.isfile(path):
                name = path
        return original(self, name, flags)
    dlopen._goveehome = True
    cffi.FFI.dlopen = dlopen


def _com_for_this_thread() -> None:
    """Windows audio is reached through COM, which each thread has to switch on."""
    import sys
    if sys.platform != "win32":
        return
    import ctypes
    try:
        ctypes.windll.ole32.CoInitializeEx(None, 0)   # COINIT_MULTITHREADED
    except (AttributeError, OSError):
        pass


def default_audio_capture():
    import sys
    if sys.platform == "win32":
        return FirstWorkingCapture([AudioCapture, SoundcardCapture])
    if sys.platform == "darwin":
        return SoundcardCapture()
    return AudioCapture()


@dataclass
class Analysis:
    bands: np.ndarray       # 0..1 per band, low to high frequencies
    level: float            # 0..1 overall loudness
    beat: bool
    centroid: float         # 0..1, where the energy sits in the spectrum


class Analyzer:
    def __init__(self, rate: int = RATE, size: int = 2048, bands: int = 24):
        self.rate = rate
        self.size = size
        self.buffer = np.zeros(size, dtype=np.float32)
        self.window = np.hanning(size).astype(np.float32)
        freqs = np.fft.rfftfreq(size, 1 / rate)
        edges = np.geomspace(40, 12000, bands + 1)
        self.band_bins = []
        for lo, hi in zip(edges[:-1], edges[1:]):
            idx = np.nonzero((freqs >= lo) & (freqs < hi))[0]
            if len(idx) == 0:
                idx = np.array([int(np.argmin(np.abs(freqs - (lo + hi) / 2)))])
            self.band_bins.append(idx)
        self.peak = np.full(bands, 0.5, dtype=np.float32)
        self.level_peak = 0.02
        self.bass_history: collections.deque = collections.deque(maxlen=40)
        self.last_beat = -1.0

    def feed(self, samples: np.ndarray) -> None:
        n = len(samples)
        if n == 0:
            return
        if n >= self.size:
            self.buffer[:] = samples[-self.size:]
        else:
            self.buffer = np.roll(self.buffer, -n)
            self.buffer[-n:] = samples

    def analyze(self, now: float, sensitivity: float = 1.0) -> Analysis:
        """Sensitivity sets how readily the lights react, not how bright they are.

        Low: only strong peaks and clear beats come through. High: quiet details
        move the lights too, and beats are picked up more easily. Each band also
        learns its own noise floor, so steady background sound doesn't light it.
        """
        s = float(np.clip(sensitivity, 0.3, 2.5))
        spectrum = np.abs(np.fft.rfft(self.buffer * self.window))
        energy = np.array([np.sqrt(np.mean(spectrum[b] ** 2)) for b in self.band_bins], dtype=np.float32)
        loud = np.log1p(energy)
        # automatic gain per band: follow the loudest recent value, slowly forget it
        self.peak = np.maximum(self.peak * 0.995, np.maximum(loud, 0.5))
        # noise floor per band: drops at once, rises slowly
        if not hasattr(self, "floor"):
            self.floor = loud.copy()
        # half per band, half overall: every band gets used, but a band that only
        # ever holds a whisper doesn't light up as much as the loud ones
        reference = 0.5 * self.peak + 0.5 * float(self.peak.max())
        # the floor never takes more than half the range, so held notes and
        # chords stay visible instead of fading out
        self.floor = np.minimum(np.minimum(self.floor + 0.004 * (self.peak - self.floor), loud),
                                0.5 * reference)
        span = np.maximum(reference - self.floor, 0.25)
        norm = np.clip((loud - self.floor) / span, 0, 1)
        bands = norm ** float(np.clip(1.9 / s, 0.55, 4.0))
        rms = float(np.sqrt(np.mean(self.buffer ** 2)))
        self.level_peak = max(self.level_peak * 0.997, rms, 0.02)
        self.level_floor = min(getattr(self, "level_floor", rms) * 1.002 + 1e-5, rms)
        level_norm = (rms - self.level_floor) / max(self.level_peak - self.level_floor, 1e-4)
        level = float(np.clip(level_norm, 0, 1) ** float(np.clip(1.4 / s, 0.5, 3.5)))
        if rms < 1e-4:
            bands[:] = 0
            level = 0.0
        bass = float(loud[:3].mean())
        avg = float(np.mean(self.bass_history)) if self.bass_history else bass
        factor = float(np.clip(1.4 - 0.15 * (s - 1), 1.08, 1.6))
        beat = (len(self.bass_history) > 8 and bass > avg * factor + 0.12 / s and rms > 1e-3
                and now - self.last_beat > 0.18)
        if beat:
            self.last_beat = now
        self.bass_history.append(bass)
        total = float(bands.sum())
        centroid = float((bands * np.arange(len(bands))).sum() / total / (len(bands) - 1)) if total > 0 else 0.0
        return Analysis(bands, level, beat, centroid)


# A recording that delivers nothing for this long is opened again. During a
# pause the audio can stop altogether (PipeWire suspends an idle output,
# WASAPI loopback sends nothing while silent), and some setups don't start
# delivering again when the music continues.
NO_AUDIO_REOPEN = 3.0


class MusicSource(Source):
    kind = "music"

    def __init__(self, config, audio_factory: Callable[[], object] | None = None):
        self.config = config
        self._audio_factory = audio_factory or default_audio_capture
        self.audio = None
        self.analyzer = Analyzer()
        self._last = 0.0
        self._phase = 0.0
        self._pulse_u = 0.0
        self._pulse_env = 0.0
        self._roll = np.zeros((64, 3), dtype=np.float32)
        self._frame: np.ndarray | None = None
        self.analysis: Analysis | None = None
        self._audio_at: float | None = None      # when samples last came in
        self._reopen_at = 0.0                     # when we last tried to reopen

    @property
    def section(self) -> dict:
        return self.config.section("music")

    def open(self) -> None:
        self.audio = self._audio_factory()
        self.audio.open()
        self.label = getattr(self.audio, "label", "System audio")

    def close(self) -> None:
        if self.audio is not None:
            self.audio.close()
            self.audio = None

    def _read_audio(self, now: float) -> np.ndarray:
        """Samples since the last frame; reopens a recording that went quiet."""
        samples = self.audio.read() if self.audio is not None else np.zeros(0, dtype=np.float32)
        if len(samples):
            self._audio_at = now
            return samples
        if self._audio_at is None:
            self._audio_at = now
        if now - self._audio_at > NO_AUDIO_REOPEN and now - self._reopen_at > NO_AUDIO_REOPEN:
            self._reopen_at = now
            log.debug("no audio for %.0f s, opening the recording again", now - self._audio_at)
            self.close()
            try:
                self.open()
            except SourceError as exc:
                # try again later; the lights stay dark meanwhile
                log.warning("could not open the recording again: %s", exc)
                self.audio = None
        return samples

    def fps(self) -> int:
        return int(self.section.get("fps", 40))

    @property
    def flowing(self) -> bool:
        return self.section.get("feel", "flowing") != "jumpy"

    def smoothing(self) -> float:
        # Jumpy: every change goes straight through. Flowing: changes glide.
        return 0.16 if self.flowing else 0.0

    def render(self, targets, now):
        s = self.section
        self.analyzer.feed(self._read_audio(now))
        a = self.analyzer.analyze(now, float(s.get("sensitivity", 1.0)))
        self.analysis = a
        dt = min(0.2, now - self._last) if self._last else 0.0
        self._last = now
        pal = palettes.palette_fn(s.get("palette", "rainbow"), s.get("colors"))
        mode = s.get("mode", "spectrum")
        brightness = float(s.get("brightness", 1.0))

        flowing = self.flowing
        if flowing:
            # colours glide with the music: no jumps, the beat only nudges the drift
            self._phase = (self._phase + dt * (0.01 + 0.06 * a.level) + (0.02 if a.beat else 0.0)) % 1.0
            if a.beat:
                self._pulse_target = (getattr(self, "_pulse_target", self._pulse_u) + 0.18) % 1.0
            target = getattr(self, "_pulse_target", self._pulse_u)
            diff = ((target - self._pulse_u + 0.5) % 1.0) - 0.5
            self._pulse_u = (self._pulse_u + diff * min(1.0, dt / 0.6)) % 1.0
            goal = a.level
            rate = dt / (0.08 if goal > self._pulse_env else 0.7)
            self._pulse_env += (goal - self._pulse_env) * min(1.0, rate)
            # bands glide too
            if not hasattr(self, "_bands") or len(self._bands) != len(a.bands):
                self._bands = a.bands.copy()
            self._bands += (a.bands - self._bands) * min(1.0, dt / 0.12)
            a = Analysis(self._bands.copy(), a.level, a.beat, a.centroid)
        else:
            # jumpy: colour jumps and a flash on every beat, fast fall-off
            self._phase = (self._phase + dt * (0.02 + 0.08 * a.level) + (0.13 if a.beat else 0.0)) % 1.0
            if a.beat:
                self._pulse_u = (self._pulse_u + 0.29) % 1.0
                self._pulse_env = 1.0
            else:
                self._pulse_env *= float(np.exp(-dt / 0.15)) if dt else 1.0
        if mode == "rolling" and flowing:
            # move the colour band smoothly: fractional steps, interpolated
            self._roll_pos = getattr(self, "_roll_pos", 0.0) + dt * (4 + 18 * a.level)
            steps = int(self._roll_pos)
            self._roll_pos -= steps
            if steps:
                self._roll = np.roll(self._roll, steps, axis=0)
                fresh = pal(np.array([self._phase + a.centroid * 0.5]))[0] * (0.15 + 0.85 * a.level)
                self._roll[:steps] = fresh
        elif mode == "rolling":
            shift = 1 + int(a.level * 3)
            self._roll = np.roll(self._roll, shift, axis=0)
            fresh = pal(np.array([self._phase + a.centroid * 0.5]))[0] * (0.1 + 0.9 * a.level)
            if a.beat:
                fresh = pal(np.array([self._pulse_u]))[0]
            self._roll[:shift] = fresh

        out = {}
        nb = len(a.bands)
        for t in targets:
            x = t.positions
            if mode == "spectrum":
                if len(x) > 1:
                    v = np.interp(x * (nb - 1), np.arange(nb), a.bands)
                    col = pal(x * 0.85 + self._phase * 0.2) * v[:, None]
                else:
                    col = pal(np.array([a.centroid * 0.85 + self._phase * 0.2])) * a.level
            elif mode == "mirror":
                # bass in the middle, treble at both ends
                d = np.abs(x - 0.5) * 2 if len(x) > 1 else np.array([0.0])
                v = np.interp(d * (nb - 1), np.arange(nb), a.bands)
                col = pal(d * 0.85 + self._phase * 0.2) * v[:, None] if len(x) > 1 else \
                    pal(np.array([self._phase])) * a.level
            elif mode == "bass":
                bass = float(np.clip(a.bands[:4].mean() * 1.3, 0, 1))
                col = pal(self._phase * 0.5 + x * 0.15) * (0.06 + 0.94 * bass)
            elif mode == "energy":
                col = pal(self._phase + x * 0.3) * (0.12 + 0.88 * a.level)
            elif mode == "pulse":
                col = pal(np.full_like(x, self._pulse_u) + x * 0.1) * max(0.05, min(1.0, self._pulse_env))
            else:  # rolling
                idx = np.clip((x * (len(self._roll) / 3 - 1)).astype(int), 0, len(self._roll) - 1)
                col = self._roll[idx]
            out[t.device.id] = np.clip(col * brightness, 0, 255)
        self._frame = self._draw(a, pal)
        return out

    def _draw(self, a: Analysis, pal) -> np.ndarray:
        h, w = 90, 160
        frame = np.zeros((h, w, 3), dtype=np.uint8)
        nb = len(a.bands)
        col_w = w // nb
        colors = pal(np.arange(nb) / nb * 0.85 + self._phase * 0.2)
        for i, v in enumerate(a.bands):
            top = h - int(v * (h - 4))
            frame[top:, i * col_w + 1:(i + 1) * col_w - 1] = colors[i].astype(np.uint8)
        return frame

    def preview(self):
        return self._frame
