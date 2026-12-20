"""Offline tests for speech requests, WAV conversion and Plugin_Remote framing."""

import getpass
import http.client
import json
import ssl
import struct
import unittest
from unittest.mock import Mock, call, patch

import waffle


def chunk(tag, data):
    return struct.pack("<4sI", tag, len(data)) + data + bytes(len(data) % 2)


def riff(*chunks):
    return chunk(b"RIFF", b"WAVE" + b"".join(chunks))


def fmt(rate=16000, channels=1, encoding=1, bits=16):
    align = channels * (bits // 8)
    return chunk(
        b"fmt ", struct.pack("<HHIIHH", encoding, channels, rate, rate * align, align, bits)
    )


class WavTests(unittest.TestCase):
    def test_mono_preserves_signed_samples_and_skips_padded_metadata(self):
        pcm = struct.pack("<5h", -32768, -1, 0, 1, 32767)
        wav = riff(chunk(b"JUNK", b"abc"), fmt(), chunk(b"data", pcm), chunk(b"LIST", b"INFO"))
        self.assertEqual(waffle.wav_to_pcm(wav), pcm)

    def test_stereo_downmix_does_not_overflow(self):
        stereo = struct.pack("<6h", -32768, -32768, 30000, 20000, 1000, -1000)
        wav = riff(fmt(channels=2), chunk(b"data", stereo))
        self.assertEqual(waffle.wav_to_pcm(wav), struct.pack("<3h", -32768, 25000, 0))

    def test_resampling_preserves_duration_and_level(self):
        for rate in (8000, 24000, 44100, 48000):
            with self.subTest(rate=rate):
                stereo = struct.pack("<hh", 30000, 10000) * (rate // 100)
                wav = riff(fmt(rate, 2), chunk(b"data", stereo))
                self.assertEqual(waffle.wav_to_pcm(wav), struct.pack("<h", 20000) * 160)

    def test_downsampling_filters_out_of_band_samples(self):
        # Taking every third sample would keep the full amplitude. Ignore edge transients.
        alternating = struct.pack("<hh", 24000, -24000) * 240
        wav = riff(fmt(48000), chunk(b"data", alternating))
        samples = struct.unpack("<160h", waffle.wav_to_pcm(wav))
        self.assertLess(max(map(abs, samples[16:-16])), 240)

    def test_rejects_non_pcm_and_unsupported_formats(self):
        for header in (
            fmt(7999),
            fmt(192001),
            fmt(channels=3),
            fmt(encoding=3),
            fmt(bits=8),
            fmt(bits=24),
        ):
            with self.subTest(header=header), self.assertRaises(ValueError):
                waffle.wav_to_pcm(riff(header, chunk(b"data", bytes(12))))

    def test_rejects_malformed_or_incomplete_audio(self):
        data = chunk(b"data", b"\x01\x02")
        cases = {
            "not WAV": b"bad",
            "wrong RIFF length": riff(fmt(), data)[:-1],
            "missing format": riff(data),
            "missing data": riff(fmt()),
            "short format": riff(chunk(b"fmt ", bytes(15)), data),
            "empty": riff(fmt(), chunk(b"data", b"")),
            "partial frame": riff(fmt(channels=2), data),
            "short data": riff(fmt(), data[:-2]),
            "duplicate audio": riff(fmt(), data, data),
            "truncated metadata after audio": riff(fmt(), data, chunk(b"JUNK", b"abcd")[:-2]),
        }
        for case, wav in cases.items():
            with self.subTest(case=case), self.assertRaises(ValueError):
                waffle.wav_to_pcm(wav)


class RequestTests(unittest.TestCase):
    key = "dummy-test-key"
    line = "テストです。"

    def setUp(self):
        connection = patch("http.client.HTTPSConnection")
        self.https = connection.start()
        self.addCleanup(connection.stop)
        certs = patch.object(ssl.SSLContext, "load_default_certs")
        certs.start()
        self.addCleanup(certs.stop)
        self.conn = self.https.return_value
        self.response = self.conn.getresponse.return_value.__enter__.return_value
        self.response.status = 200

    def test_single_verified_https_post_returns_decoded_pcm(self):
        pcm = struct.pack("<h", 1234)
        self.response.read.return_value = riff(fmt(), chunk(b"data", pcm))
        self.assertEqual(waffle.synthesize(self.line, api_key=self.key), pcm)
        self.https.assert_called_once()
        self.assertEqual(self.https.call_args.args, ("aniwaffle.com",))
        tls = self.https.call_args.kwargs["context"]
        self.assertTrue(tls.check_hostname)
        self.assertEqual(tls.verify_mode, ssl.CERT_REQUIRED)
        self.conn.request.assert_called_once()
        method, path, body, headers = self.conn.request.call_args.args
        self.assertEqual((method, path), ("POST", "/v1/audio/speech"))
        self.assertEqual(headers["Authorization"], "Bearer " + self.key)
        self.assertEqual(headers["Content-Type"], "application/json")
        self.assertEqual(headers["Accept"], "audio/wav")
        self.assertEqual(
            json.loads(body),
            {
                "model": "waffle:0.1-preview",
                "voice": "builtin_voice_051",
                "input": self.line,
                "response_format": "wav",
            },
        )
        self.conn.close.assert_called_once()

    def test_redirects_and_errors_do_not_retry_or_read_response_body(self):
        for status in (301, 302, 303, 307, 308, 401, 429, 500):
            with self.subTest(status=status):
                self.https.reset_mock()
                self.response.status = status
                with self.assertRaisesRegex(RuntimeError, str(status)) as raised:
                    waffle.synthesize(self.line, api_key=self.key)
                self.assertNotIn(self.key, str(raised.exception))
                self.https.assert_called_once()
                self.conn.request.assert_called_once()
                self.response.read.assert_not_called()
                self.conn.close.assert_called_once()

    def test_transport_failure_hides_request_details(self):
        for error in (http.client.HTTPException, TimeoutError, ValueError):
            with self.subTest(error=error):
                self.https.reset_mock()
                self.conn.request.side_effect = error(self.key + self.line)
                with self.assertRaises(RuntimeError) as raised:
                    waffle.synthesize(self.line, api_key=self.key)
                self.assertNotIn(self.key, str(raised.exception))
                self.assertNotIn(self.line, str(raised.exception))
                self.assertTrue(raised.exception.__suppress_context__)
                self.conn.request.assert_called_once()
                self.conn.close.assert_called_once()

    def test_response_size_is_bounded_before_conversion(self):
        wav = riff(fmt(), chunk(b"data", b"\0\0"))
        self.response.read.return_value = wav
        with patch.object(waffle, "MAX_WAV", len(wav) - 1), self.assertRaises(ValueError):
            waffle.synthesize(self.line, api_key=self.key)
        self.response.read.assert_called_once_with(len(wav))

    def test_invalid_input_never_connects(self):
        for text, key in (("　", self.key), (self.line, ""), (self.line, "bad\r\nkey")):
            with self.subTest(text=text, key=key), self.assertRaises(ValueError):
                waffle.synthesize(text, api_key=key)
        self.https.assert_not_called()

    @patch.dict("os.environ", {"ANIWAFFLE_API_KEY": ""})
    @patch("getpass.getpass", side_effect=getpass.GetPassWarning)
    def test_key_prompt_requires_hidden_terminal_input(self, prompt):
        with patch("sys.stdin.isatty", return_value=False), self.assertRaises(ValueError):
            waffle.read_key()
        prompt.assert_not_called()
        with patch("sys.stdin.isatty", return_value=True), self.assertRaises(ValueError):
            waffle.read_key()
        prompt.assert_called_once()


class TransportTests(unittest.TestCase):
    @patch("waffle.time.sleep")
    def test_frames_keep_pcm_and_pad_last_block_with_silence(self, sleep):
        sock = Mock()
        sock.getpeername.return_value = ("127.0.0.1", 39393)
        for length in (2, 512, 1024, 1600):
            with self.subTest(length=length):
                sock.reset_mock()
                pcm = b"\x01\x02" * (length // 2)
                waffle.send_audio(sock, pcm)
                start, *frames, end = sock.sendall.call_args_list
                self.assertEqual(start, call(b"SNDFILE\n"))
                self.assertEqual(end, call(b"SNDBRKS\n"))
                payload = bytearray()
                for frame in frames:
                    packet = frame.args[0]
                    part = packet[7:]
                    self.assertTrue(0 < len(part) <= 1024)
                    self.assertEqual(packet[:7], b"SND%04d" % len(part))
                    payload.extend(part)
                self.assertEqual(payload, pcm + bytes(512 - length % 512 + 128))

    def test_invalid_pcm_or_nonlocal_peer_receives_nothing(self):
        sock = Mock()
        sock.getpeername.return_value = ("127.0.0.1", 39393)
        for pcm in (b"", b"x", "text", None):
            with self.subTest(pcm=pcm), self.assertRaises(ValueError):
                waffle.send_audio(sock, pcm)
        sock.getpeername.return_value = ("192.0.2.1", 39393)
        with self.assertRaises(ValueError):
            waffle.send_audio(sock, b"\0\0")
        sock.sendall.assert_not_called()
