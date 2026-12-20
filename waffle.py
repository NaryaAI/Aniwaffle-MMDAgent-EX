"""Fixed Waffle Mono speech request and MMDAgent-EX 2.1 audio transport."""

import getpass
import http.client
import ipaddress
import json
import math
import operator
import os
import re
import ssl
import struct
import sys
import time
import warnings
from array import array
from contextlib import closing
from functools import lru_cache

MODEL = "waffle:0.1-preview"
VOICE = "builtin_voice_051"
RATE = 16_000
MAX_WAV = 64 * 1024 * 1024


def read_key():
    key = os.environ.get("ANIWAFFLE_API_KEY")
    if not key:
        # getpass normally falls back to echoed input if it cannot hide typing.
        if not sys.stdin.isatty():
            raise ValueError("非表示入力には端末が必要です。ANIWAFFLE_API_KEY も使えます。")
        with warnings.catch_warnings():
            warnings.simplefilter("error", getpass.GetPassWarning)
            try:
                key = getpass.getpass("Aniwaffle API キー（非表示） > ")
            except getpass.GetPassWarning:
                raise ValueError("入力を非表示にできないため中止しました。") from None
    if not re.fullmatch(r"[!-~]+", key):
        raise ValueError("API キーを確認してください。")
    return key


def synthesize(text, *, api_key) -> bytes:
    """One HTTPS POST. No proxy discovery, redirects, retries or alternate models."""
    if not text.strip() or not re.fullmatch(r"[!-~]+", api_key):
        raise ValueError("台詞と API キーを確認してください。")
    body = json.dumps(
        {"model": MODEL, "voice": VOICE, "input": text, "response_format": "wav"}
    ).encode()
    headers = {
        "Authorization": "Bearer " + api_key,
        "Content-Type": "application/json",
        "Accept": "audio/wav",
    }
    try:
        tls = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        tls.load_default_certs()
        with closing(
            http.client.HTTPSConnection("aniwaffle.com", timeout=60, context=tls)
        ) as connection:
            connection.set_debuglevel(0)
            connection.request("POST", "/v1/audio/speech", body, headers)
            with connection.getresponse() as response:
                if response.status != 200:
                    raise RuntimeError(f"Waffle Mono のリクエスト失敗（HTTP {response.status}）")
                data = response.read(MAX_WAV + 1)
    except (http.client.HTTPException, OSError, ValueError) as error:
        # Never print remote bodies, redirects, exception details or headers.
        raise RuntimeError(f"Waffle Mono に接続できません（{type(error).__name__}）") from None
    return wav_to_pcm(data)


def _read_wav(data):
    """Check RIFF sizes and the PCM layout, skipping padded metadata chunks."""
    if len(data) > MAX_WAV:
        raise ValueError("WAV exceeds 64 MiB")
    if (
        len(data) < 12
        or data[:4] != b"RIFF"
        or data[8:12] != b"WAVE"
        or int.from_bytes(data[4:8], "little") + 8 != len(data)
    ):
        raise ValueError("expected a complete RIFF/WAVE file")
    pos = 12
    fmt = None
    audio = None
    while pos + 8 <= len(data):
        tag, size = struct.unpack_from("<4sI", data, pos)
        pos += 8
        end = pos + size
        if end > len(data):
            raise ValueError("truncated WAV chunk")
        if tag == b"fmt ":
            if fmt is not None or size < 16:
                raise ValueError("truncated WAV format")
            fmt = struct.unpack_from("<HHIIHH", data, pos)
        elif tag == b"data":
            if audio is not None:
                raise ValueError("multiple WAV data chunks")
            if fmt is None:
                raise ValueError("missing WAV format")
            encoding, channels, rate, byte_rate, align, bits = fmt
            if (
                encoding != 1
                or channels not in (1, 2)
                or bits != 16
                or align != channels * 2
                or byte_rate != rate * align
                or not 8_000 <= rate <= 192_000
            ):
                raise ValueError("expected 16-bit PCM WAV, mono or stereo, 8–192 kHz")
            if not size or size % align:
                raise ValueError("empty or incomplete WAV frames")
            audio = rate, channels, data[pos:end]
        pos = end + (size % 2)
    if pos != len(data):
        raise ValueError("incomplete WAV metadata")
    if audio is None:
        raise ValueError("missing WAV audio data")
    return audio


def _resample(samples, rate):
    """Windowed sinc low-pass filter, with coefficients shared across phases."""
    # Downsampling by selecting every third 48 kHz sample folds treble into speech.
    cutoff = 0.90 * min(1, RATE / rate)
    radius = math.ceil(8 / cutoff)

    @lru_cache(maxsize=256)
    def kernel(phase):
        weights = []
        for offset in range(1 - radius, radius + 1):
            x = math.pi * (offset - phase / RATE)
            sinc = math.sin(x * cutoff) / x if x else cutoff
            weights.append(sinc * (1 + math.cos(x / radius)))
        scale = sum(weights)
        return tuple(w / scale for w in weights)

    count = max(1, (len(samples) * RATE + rate // 2) // rate)
    padded = samples[:1] * (radius - 1) + samples + samples[-1:] * radius
    output = array("h")
    for n in range(count):
        start, phase = divmod(n * rate, RATE)
        window = padded[start : start + 2 * radius]
        value = round(sum(map(operator.mul, window, kernel(phase))))
        output.append(max(-32768, min(32767, value)))
    return output


def wav_to_pcm(data) -> bytes:
    """Convert a complete 16-bit PCM WAV byte string to 16 kHz mono s16le."""
    rate, channels, pcm = _read_wav(data)
    if rate == RATE and channels == 1:
        return pcm
    samples = array("h", pcm)
    if sys.byteorder != "little":
        samples.byteswap()
    if channels == 2:
        pairs = iter(samples)
        samples = array("h", ((left + right) // 2 for left, right in zip(pairs, pairs)))
    if rate != RATE:
        samples = _resample(samples, rate)
    if sys.byteorder != "little":
        samples.byteswap()
    return samples.tobytes()


def send_audio(sock, pcm):
    """Send one clip after __AV_START and __AV_SETMODEL on this connection."""
    if not ipaddress.ip_address(sock.getpeername()[0]).is_loopback:
        raise ValueError("MMDAgent-EX must be on loopback")
    if not isinstance(pcm, bytes) or not pcm or len(pcm) % 2:
        raise ValueError("expected nonempty 16-bit PCM bytes")
    # v2.1 can clear the last partial output block. Put only silence there.
    pcm += bytes(512 - len(pcm) % 512 + 128)
    sock.sendall(b"SNDFILE\n")
    start = time.monotonic()
    for offset in range(0, len(pcm), 1024):
        ahead = offset / (2 * RATE) - (time.monotonic() - start)
        if ahead > 5:
            time.sleep(ahead - 4)
        chunk = pcm[offset : offset + 1024]
        sock.sendall(b"SND%04d" % len(chunk) + chunk)
    sock.sendall(b"SNDBRKS\n")
    # The protocol has no playback acknowledgment.
    remaining = len(pcm) / (2 * RATE) - (time.monotonic() - start)
    time.sleep(max(0, remaining) + 0.60)
