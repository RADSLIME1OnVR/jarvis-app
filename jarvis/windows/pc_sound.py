"""What the PC itself is playing, such as a friend in a call. Only the last seconds, only in memory, and only looked at when he hears something."""

import threading
import time
from collections import deque
from ctypes import HRESULT, POINTER, byref, c_byte, c_longlong, c_uint32, c_uint64, cast, string_at
from ctypes.wintypes import DWORD

import comtypes
import numpy as np
from comtypes import COMMETHOD, GUID, IUnknown
from pycaw.api.audioclient import IAudioClient
from pycaw.utils import AudioUtilities

from .sound import resample

KEEP = 40.0  # seconds, a little longer than the longest command
SILENCE = 30  # loudness, on the same scale as the microphone's
SPEAKERS, USUAL, CALLS = 0, 0, 2  # calls can have speakers of their own in Windows
LOOPBACK, SILENT, FLOAT, EXTENSIBLE = 0x20000, 0x2, 3, 0xFFFE


class IAudioCaptureClient(IUnknown):
    _iid_ = GUID("{C8ADBD64-E71E-48a0-A4DE-185C395CD317}")
    _methods_ = (
        COMMETHOD(
            [], HRESULT, "GetBuffer",
            (["out"], POINTER(POINTER(c_byte)), "data"), (["out"], POINTER(c_uint32), "frames"), (["out"], POINTER(DWORD), "flags"),
            (["out"], POINTER(c_uint64), "position"), (["out"], POINTER(c_uint64), "time"),
        ),
        COMMETHOD([], HRESULT, "ReleaseBuffer", (["in"], c_uint32, "frames")),
        COMMETHOD([], HRESULT, "GetNextPacketSize", (["out"], POINTER(c_uint32), "frames")),
    )  # fmt: skip


class Output:
    """One pair of speakers or headphones."""

    def __init__(self, device) -> None:
        self.client = device.Activate(IAudioClient._iid_, comtypes.CLSCTX_ALL, None).QueryInterface(IAudioClient)
        shape = self.client.GetMixFormat()
        kind = shape.contents
        self.rate, self.channels, self.bytes, self.width = kind.nSamplesPerSec, kind.nChannels, kind.nBlockAlign, kind.wBitsPerSample
        tag = kind.wFormatTag
        if tag == EXTENSIBLE:  # the real kind is further on
            tag = int.from_bytes(string_at(cast(shape, POINTER(c_byte)), 28)[24:28], "little")
        self.type = {(FLOAT, 32): np.float32, (1, 16): np.int16, (1, 32): np.int32}.get((tag, self.width))
        if self.type is None:
            raise OSError("these speakers use a kind of sound that I don't know")
        self.client.Initialize(0, LOOPBACK, c_longlong(10_000_000), c_longlong(0), shape, None)  # room for a second
        self.source = self.client.GetService(byref(IAudioCaptureClient._iid_)).QueryInterface(IAudioCaptureClient)
        self.client.Start()

    def read(self) -> np.ndarray:
        """What came out since last time, as one channel from -1 to 1. Nothing arrives while the PC is quiet."""
        pieces = []
        while self.source.GetNextPacketSize():
            data, frames, flags, *_ = self.source.GetBuffer()
            if frames and not flags & SILENT:
                sound = np.frombuffer(string_at(data, frames * self.bytes), dtype=self.type).reshape(frames, self.channels)
                loudest = 1 if self.type is np.float32 else 2 ** (self.width - 1)
                pieces.append(sound.astype(np.float32).mean(axis=1) / loudest)
            self.source.ReleaseBuffer(frames)
        return np.concatenate(pieces) if pieces else np.zeros(0, np.float32)


class PcSound:
    def __init__(self) -> None:
        self.pieces: deque[tuple[float, str, int, np.ndarray]] = deque()  # when it ended, which speakers, rate, sound
        self.wanted = threading.Event()
        self.wanted.set()
        self.problem = ""
        threading.Thread(target=self._record, daemon=True).start()

    def _record(self) -> None:
        comtypes.CoInitialize()
        while self.wanted.is_set():
            try:
                self._follow()
            except Exception as error:  # unplugged, or no speakers at all; the microphone works without this
                if str(error) != self.problem:
                    self.problem = str(error)
                    print(f"I can't tell what the PC itself is playing: {error}", flush=True)
                time.sleep(10)

    @staticmethod
    def _devices() -> dict[str, object]:
        known = AudioUtilities.GetDeviceEnumerator()
        found = (known.GetDefaultAudioEndpoint(SPEAKERS, role) for role in (USUAL, CALLS))
        return {device.GetId(): device for device in found}

    def _follow(self) -> None:
        devices = self._devices()
        outputs = {name: Output(device) for name, device in devices.items()}
        looked = time.monotonic()
        while self.wanted.is_set():
            time.sleep(0.05)
            now = time.monotonic()
            for name, output in outputs.items():
                if len(sound := output.read()):
                    self.pieces.append((now, name, output.rate, sound))
            while self.pieces and self.pieces[0][0] < now - KEEP:
                self.pieces.popleft()
            if now - looked > 5:  # headphones may have been plugged in
                looked = now
                if self._devices().keys() != devices.keys():
                    return

    def last(self, seconds: float, rate: int) -> list[np.ndarray]:
        """What each of the speakers played in the last seconds, as the microphone would have it. Leaves out quiet ones."""
        since = time.monotonic() - seconds
        by_name: dict[str, tuple[int, list[np.ndarray]]] = {}
        for when, name, own, sound in list(self.pieces):
            if when >= since:
                by_name.setdefault(name, (own, []))[1].append(sound)
        heard = [(np.clip(resample(np.concatenate(pieces), own, rate), -1, 1) * 32767).astype(np.int16) for own, pieces in by_name.values()]
        return [h for h in heard if np.abs(h.astype(np.int32)).mean() > SILENCE]
