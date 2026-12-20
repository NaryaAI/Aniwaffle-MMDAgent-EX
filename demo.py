"""Connect Aniwaffle TTS to MMDAgent-EX 2.1 on this computer."""

import argparse
import re
import socket
import subprocess
import sys
import tempfile
import time
from contextlib import ExitStack, suppress
from pathlib import Path

# Keep sibling imports working even under python3 -I.
sys.path.insert(0, str(Path(__file__).resolve().parent))
import host
import meter
import waffle

LINES = ("こんにちは、聞こえますか？", "今度はあなたのセリフを試してみましょう。")


def validate(line):
    if (
        not line.strip()
        or len(line) > 80
        or "|" in line
        or not line.replace("　", " ").isprintable()
    ):
        raise ValueError("台詞は 1〜80 文字で入力してください（| と改行は使用不可）。")


class Session:
    def __init__(self, sock, stream, alias):
        self.sock = sock
        self.stream = stream
        self.alias = alias

    def send(self, message):
        self.sock.sendall((message + "\n").encode("utf-8"))

    def wait_for(self, expected, timeout=45):
        deadline = time.monotonic() + timeout
        while (remaining := deadline - time.monotonic()) > 0:
            self.sock.settimeout(remaining)
            raw = self.stream.readline(8192)
            if not raw or not raw.endswith(b"\n"):
                raise ConnectionError("MMDAgent-EX との接続が切れました。")
            event = raw.rstrip(b"\r\n").decode("utf-8", errors="replace")
            if event in expected:
                return event
            # Native choices have no prompt IDs. Never use an unrelated choice.
            if event.startswith(("PROMPT_SHOW|", "PROMPT_EVENT_SELECTED|")):
                raise RuntimeError("別の確認画面を検出したため中止しました。")
            if event in (f"MODEL_EVENT_DELETE|{self.alias}", "AVATAR|END"):
                raise RuntimeError("キャラクターの接続が終了しました。")
        raise TimeoutError("MMDAgent-EX の応答待ちがタイムアウトしました。")

    def start(self, model):
        if model is not None:
            self.send(f"MODEL_ADD|{self.alias}|{model.as_posix()}")
            self.wait_for({f"MODEL_EVENT_ADD|{self.alias}"})
        else:
            input("キャラクターが表示されたら Return > ")
        self.send("__AV_START")
        self.send(f"__AV_SETMODEL,{self.alias}")
        self.wait_for({"AVATAR|START"})
        time.sleep(0.6)  # Give Plugin_Remote's audio thread time to start.

    def speak(self, line, key, status, on_audio=None):
        validate(line)
        prompt = f"PROMPT_SHOW|{line}|Waffle で読み上げる|キャンセル"
        status("MMDAgent-EX で「Waffle で読み上げる」か「キャンセル」を選択してください。")
        self.send(prompt)
        self.wait_for({prompt})
        selected = self.wait_for(
            {"PROMPT_EVENT_SELECTED|0", "PROMPT_EVENT_SELECTED|1", "PROMPT_EVENT_SELECTED|-1"},
            timeout=120,
        )
        if selected != "PROMPT_EVENT_SELECTED|0":
            status("キャンセルしました。音声生成のリクエストは送信していません。")
            return False
        status("Waffle Mono で音声を生成中")
        pcm = waffle.synthesize(line, api_key=key)
        if on_audio:
            on_audio(pcm)
        status("音声をアプリに転送中")
        self.sock.settimeout(15)
        waffle.send_audio(self.sock, pcm)
        status("音声の送信が完了しました。")
        return True


def terminal(session, key):
    for i, example in enumerate(LINES, 1):
        line = input(f"台詞 {i}/2（Return で「{example}」）> ").strip() or example
        session.speak(line, key, print)


def parse_args(argv):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument(
        "--check",
        action="store_true",
        help="open a session and verify Plugin_Remote without an API key",
    )
    mode.add_argument("--wav", type=Path, help="play a local 16-bit PCM WAV without using the API")
    mode.add_argument(
        "--online", action="store_true", help="enable paid synthesis after each native confirmation"
    )
    parser.add_argument(
        "--gui", action="store_true", help="use a Japanese Tk input window with --online"
    )
    parser.add_argument(
        "--host",
        type=Path,
        help="folder containing the MMDAgent-EX executable, or the executable itself",
    )
    character = parser.add_mutually_exclusive_group()
    character.add_argument(
        "--sample", action="store_true", help="generate the Meter robot in a temporary folder"
    )
    character.add_argument("--character", type=Path, help="your .pmd, next to its .pmd.shapemap")
    character.add_argument(
        "--existing", action="store_true", help="start your own configured host separately"
    )
    parser.add_argument("--alias", default="0", help="MMDAgent-EX character alias (default 0)")
    parser.add_argument(
        "--port", type=int, help="loopback TCP port (default automatic, 39393 with --existing)"
    )
    args = parser.parse_args(argv)
    if args.existing and args.host:
        parser.error("--existing cannot be combined with --host")
    if args.gui and not args.online:
        parser.error("--gui requires --online")
    if not re.fullmatch(r"[A-Za-z0-9_.-]{1,64}", args.alias):
        parser.error("invalid character alias")
    if args.port is not None and not 1 <= args.port <= 65535:
        parser.error("invalid port")
    return args


def main(argv=None):
    args = parse_args(argv)
    if host.windows_audio_missing():
        message = (
            "No Windows audio output. Select a playback device or enable Remote Audio and restart."
        )
        if not args.check:
            raise RuntimeError(message)
        print(f"WARNING: {message}", file=sys.stderr)
    if args.gui:
        try:
            from window import run
        except ImportError:
            raise RuntimeError("Tk が必要です。端末で使う場合は --gui を外してください。") from None
    if args.wav:
        with args.wav.open("rb") as source:
            pcm = waffle.wav_to_pcm(source.read(waffle.MAX_WAV + 1))
    if args.online:
        print(f"Aniwaffle · Waffle Mono · {waffle.MODEL} · {waffle.VOICE}")
        print(
            "確認した台詞を https://aniwaffle.com/v1/audio/speech に送信します。料金が発生する場合があります。"
        )

    with ExitStack() as stack:
        model = process = None
        if not args.existing:
            character = args.character
            if args.sample:
                folder = stack.enter_context(tempfile.TemporaryDirectory(prefix="meter-"))
                character = meter.build(Path(folder))
            executable, model = host.check_inputs(args.host, character)

        with socket.socket() as server:
            if sys.platform == "win32":
                server.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            server.bind(("127.0.0.1", args.port or (39393 if args.existing else 0)))
            server.listen(1)
            port = server.getsockname()[1]
            print(f"Waiting for MMDAgent-EX on 127.0.0.1:{port} ...", flush=True)
            if not args.existing:
                process = stack.enter_context(
                    host.launch(executable, model, port, sample=args.sample)
                )
            sock = stack.enter_context(host.accept(server, process))
        stream = stack.enter_context(sock.makefile("rb"))
        session = Session(sock, stream, args.alias)
        session.start(model)
        try:
            if args.check:
                print(
                    "OK: Plugin_Remote sent AVATAR|START. No synthesis or audio playback requested."
                )
            elif args.wav:
                waffle.send_audio(sock, pcm)
                print("Local WAV sent to MMDAgent-EX.")
            else:
                key = waffle.read_key()
                if args.gui:
                    run(session, key, validate)
                else:
                    terminal(session, key)
        finally:
            with suppress(OSError):
                session.send("__AV_END")


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        if stream.encoding and stream.encoding.lower() != "utf-8" and not stream.isatty():
            stream.reconfigure(encoding="utf-8")
    try:
        main()
    except (EOFError, KeyboardInterrupt):
        sys.exit(130)
    except (ValueError, OSError, RuntimeError, subprocess.SubprocessError) as exc:
        sys.exit(f"中止しました。{exc}")
