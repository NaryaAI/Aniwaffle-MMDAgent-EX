"""Exercise Tk and the host's native prompts locally. No API key or audio output."""

import argparse
import socket
import sys
import tempfile
import tkinter as tk
from contextlib import ExitStack, suppress
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_desktop import PromptProbe

import demo
import host
import meter
import waffle
import window


class GuiProbe(PromptProbe):
    def wait_for(self, expected, timeout=45):
        event = super().wait_for(expected, timeout)
        if event.startswith("PROMPT_EVENT_SELECTED|"):
            choice = "1" if self.direction == "Up" else "0"
            if event != f"PROMPT_EVENT_SELECTED|{choice}":
                raise AssertionError(f"Unexpected native selection: {event}")
        return event


def widgets(parent):
    for child in parent.winfo_children():
        yield child
        yield from widgets(child)


def exercise(probe):
    original = "集合は八時です。"
    revised = "集合は九時です。"
    pcm = bytes(320)
    completed = []
    errors = []

    class TestWindow(tk.Tk):
        def mainloop(self):
            (self.entry,) = (w for w in widgets(self) if isinstance(w, tk.Entry))
            (self.button,) = (w for w in widgets(self) if isinstance(w, tk.Button))
            self.after(70000, self.timeout)
            self.after(1500, self.submit, original, "Up")
            super().mainloop()

        def report_callback_exception(self, kind, error, traceback):
            # Tk normally prints callback failures without failing the process.
            errors.append(error)
            self.destroy()

        def timeout(self):
            raise TimeoutError("Timed out waiting for the Tk controls to recover")

        def submit(self, line, direction):
            probe.direction = direction
            self.entry.delete(0, tk.END)
            self.entry.insert(0, line)
            self.button.invoke()
            self.button.invoke()
            if self.button["state"] != "disabled" or self.entry["state"] != "readonly":
                raise AssertionError("Controls remained active during submission")
            self.after(50, self.wait_ready, line)

        def wait_ready(self, line):
            if self.button["state"] == "disabled":
                self.after(50, self.wait_ready, line)
                return
            if self.entry["state"] != "normal" or self.entry.get() != line:
                raise AssertionError("The submitted text should be editable again")
            completed.append(line)
            if line == original:
                speech.assert_not_called()
                transfer.assert_not_called()
                self.after(1200, self.submit, revised, "Down")
            else:
                self.destroy()

    with (
        patch.object(tk, "Tk", TestWindow),
        patch.object(socket.socket, "connect", side_effect=AssertionError("Outbound connection")),
        patch.object(waffle, "synthesize", return_value=pcm) as speech,
        patch.object(waffle, "send_audio") as transfer,
        patch.object(probe, "speak", wraps=probe.speak) as speak,
    ):
        window.run(probe, "dummy", demo.validate)
    if errors:
        raise errors[0]
    if completed != [original, revised] or [c.args[0] for c in speak.call_args_list] != completed:
        raise AssertionError("Expected exactly one submission per line")
    speech.assert_called_once_with(revised, api_key="dummy")
    transfer.assert_called_once_with(probe.sock, pcm)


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
        probe = GuiProbe(sock, stack.enter_context(sock.makefile("rb")), "0")
        probe.start(model)
        try:
            exercise(probe)
        finally:
            with suppress(OSError):
                probe.send("__AV_END")
    print("OK: Tk double-click, cancel, edit, confirm and re-enable. Mock speech and transfer.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", required=True, type=Path)
    check(parser.parse_args().host)
