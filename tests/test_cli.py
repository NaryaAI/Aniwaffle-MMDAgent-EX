"""Run the CLI against a loopback peer, without a host binary or speech service."""

import io
import socket
import sys
import tempfile
import unittest
import wave
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, redirect_stdout
from pathlib import Path
from unittest.mock import patch

import demo


class CliTests(unittest.TestCase):
    pcm = b"\x01\x02" * 800

    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.root = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        self.output = stack.enter_context(redirect_stdout(io.StringIO()))
        self.no_device = stack.enter_context(
            patch("host.windows_audio_missing", return_value=False)
        )
        self.key = stack.enter_context(patch("waffle.read_key", return_value="dummy-key"))
        self.speech = stack.enter_context(patch("waffle.synthesize", return_value=self.pcm))
        self.popen = stack.enter_context(patch("host.subprocess.Popen"))
        self.popen.return_value.__enter__.return_value.poll.return_value = None
        stack.enter_context(patch("time.sleep"))

    def run_cli(self, args, peer, answers=()):
        # Connect only after listen(), avoiding a free-port lookup or retry loop.
        # Even --existing uses an ephemeral port so parallel tests cannot collide.
        with socket.socket() as client, ThreadPoolExecutor(max_workers=1) as pool:
            client.settimeout(5)

            def exchange():
                with client, client.makefile("rb") as stream:
                    peer(client, stream)
                    self.assertEqual(stream.readline(), b"__AV_END\n")
                    self.assertEqual(stream.read(1), b"")

            class Listener(socket.socket):
                def bind(server, address):
                    self.assertEqual(address[0], "127.0.0.1")
                    super().bind((address[0], 0))

                def listen(server, backlog):
                    super().listen(backlog)
                    client.connect(server.getsockname())
                    self.peer_result = pool.submit(exchange)

            with patch("socket.socket", Listener), patch("builtins.input", side_effect=answers):
                demo.main(args)
            self.peer_result.result(timeout=6)
        self.assertNotIn("dummy-key", self.output.getvalue())

    def handshake(self, client, stream):
        self.assertEqual(stream.readline(), b"__AV_START\n")
        self.assertEqual(stream.readline(), b"__AV_SETMODEL,0\n")
        client.sendall(b"AVATAR|START\n")

    def check_audio(self, stream):
        self.assertEqual(stream.readline(), b"SNDFILE\n")
        audio = bytearray()
        while True:
            header = stream.read(7)
            if header == b"SNDBRKS":
                self.assertEqual(stream.read(1), b"\n")
                break
            self.assertEqual(header[:3], b"SND")
            size = int(header[3:])
            self.assertTrue(0 < size <= 1024)
            audio.extend(stream.read(size))
        self.assertEqual(audio, self.pcm + bytes(512 - len(self.pcm) % 512 + 128))

    def test_no_output_device_stops_before_requesting_an_api_key(self):
        self.no_device.return_value = True
        with self.assertRaisesRegex(RuntimeError, "No Windows audio output"):
            demo.main(["--sample", "--online"])
        self.popen.assert_not_called()
        self.key.assert_not_called()
        self.speech.assert_not_called()

    def test_check_sample_handshake_and_cleanup(self):
        windows = sys.platform == "win32"
        binary = self.root / ("MMDAgent-EX.exe" if windows else "MMDAgent-EX")
        binary.touch()
        binary.chmod(0o755)
        files = (
            ["Plugins/Plugin_Remote.dll", "DLLs64/samplerate.dll", "DLLs64/sndfile.dll"]
            if windows
            else ["Plugins/Plugin_Remote.so"]
        )
        for name in files + ["AppData/Julius/jconf_phone.txt"]:
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.touch()

        def peer(client, stream):
            command, alias, name = stream.readline().decode().rstrip().split("|")
            self.assertEqual((command, alias), ("MODEL_ADD", "0"))
            model = Path(name)
            self.assertTrue(model.is_file())
            self.assertTrue(model.with_suffix(".pmd.shapemap").is_file())
            self.model_dir = model.parent
            client.sendall(b"MODEL_EVENT_ADD|0\n")
            self.handshake(client, stream)

        self.run_cli(["--check", "--sample", "--host", str(self.root)], peer)
        self.assertIn("AVATAR|START", self.output.getvalue())
        self.assertFalse(self.model_dir.exists())
        self.assertFalse(self.popen.call_args.kwargs["cwd"].exists())
        self.key.assert_not_called()
        self.speech.assert_not_called()

    def test_existing_wav_plays_local_file_without_credentials(self):
        path = self.root / "test.wav"
        with wave.open(str(path), "wb") as wav:
            wav.setparams((1, 2, 16000, 0, "NONE", ""))
            wav.writeframes(self.pcm)

        def peer(client, stream):
            self.handshake(client, stream)
            self.check_audio(stream)

        self.run_cli(["--existing", "--wav", str(path)], peer, [""])
        self.popen.assert_not_called()
        self.key.assert_not_called()
        self.speech.assert_not_called()

    def test_online_only_confirmed_turn_requests_audio(self):
        lines = ("キャンセルの例", "確認の例")

        def peer(client, stream):
            self.handshake(client, stream)
            for text, selection in zip(lines, (1, 0)):
                prompt = f"PROMPT_SHOW|{text}|Waffle で読み上げる|キャンセル\n".encode()
                self.assertEqual(stream.readline(), prompt)
                self.speech.assert_not_called()
                client.sendall(prompt + f"PROMPT_EVENT_SELECTED|{selection}\n".encode())
            self.check_audio(stream)

        self.run_cli(["--existing", "--online"], peer, ["", *lines])
        self.popen.assert_not_called()
        self.key.assert_called_once_with()
        self.speech.assert_called_once_with(lines[1], api_key="dummy-key")
