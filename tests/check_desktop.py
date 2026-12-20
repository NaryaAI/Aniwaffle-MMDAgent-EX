"""Test real native prompts on a temporary sample scene. No API key or sound."""

import argparse
import socket
import sys
import tempfile
import time
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import demo
import host
import meter
import waffle


class PromptProbe(demo.Session):
    """Drive only this test's prompts through the host's own keyboard events."""

    def wait_for(self, expected, timeout=45):
        event = super().wait_for(expected, min(timeout, 30))
        if event.startswith("PROMPT_SHOW|"):
            time.sleep(1.0)
            # The initial cursor is unset. Up selects the last option, Down the first.
            for key in (self.direction, "Return"):
                self.send(f"REMOTEKEY_DOWN|{key}")
                self.send(f"REMOTEKEY_UP|{key}")
                time.sleep(0.28)
        else:
            print(event, flush=True)
        return event


def check(folder):
    with ExitStack() as stack:
        work = stack.enter_context(tempfile.TemporaryDirectory())
        binary, model = host.check_inputs(folder, meter.build(Path(work)))
        with socket.socket() as server:
            server.bind(("127.0.0.1", 0))
            server.listen(1)
            port = server.getsockname()[1]
            process = stack.enter_context(host.launch(binary, model, port, sample=True))
            sock = stack.enter_context(host.accept(server, process))
        probe = PromptProbe(sock, stack.enter_context(sock.makefile("rb")), "0")
        speech = stack.enter_context(patch.object(waffle, "synthesize", return_value=bytes(2)))
        transfer = stack.enter_context(patch.object(waffle, "send_audio"))
        probe.start(model)
        try:
            time.sleep(1.5)
            probe.direction = "Up"
            probe.speak("キャンセルのテスト", "dummy", Mock())
            speech.assert_not_called()
            transfer.assert_not_called()
            time.sleep(1.2)
            probe.direction = "Down"
            line = "こんにちは、聞こえますか？"
            probe.speak(line, "dummy", Mock())
            speech.assert_called_once_with(line, api_key="dummy")
            transfer.assert_called_once_with(sock, bytes(2))
        finally:
            probe.send("__AV_END")
    print("OK: cancellation and confirmation. Speech and audio transport were mocked.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", required=True, type=Path)
    check(parser.parse_args().host)
