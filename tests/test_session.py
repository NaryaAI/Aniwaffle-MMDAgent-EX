"""Exercise the native confirmation protocol without starting a host."""

import io
import unittest
from unittest.mock import Mock, call, patch

import demo


def prompt(line):
    return f"PROMPT_SHOW|{line}|Waffle で読み上げる|キャンセル\n".encode()


CONFIRM = b"PROMPT_EVENT_SELECTED|0\n"
CANCEL = b"PROMPT_EVENT_SELECTED|1\n"


class SessionTests(unittest.TestCase):
    line = "テストです。"
    key = "dummy-test-key"

    def setUp(self):
        self.sock = Mock()
        self.status = Mock()
        self.audio = Mock()
        synthesize = patch.object(demo.waffle, "synthesize", return_value=b"\x01\x02")
        send = patch.object(demo.waffle, "send_audio")
        self.synthesize = synthesize.start()
        self.addCleanup(synthesize.stop)
        self.send = send.start()
        self.addCleanup(send.stop)

    def speak(self, events, line=line):
        stream = io.BytesIO(events)
        session = demo.Session(self.sock, stream, "hero")
        return session.speak(line, self.key, self.status, self.audio)

    def assert_no_audio(self):
        self.synthesize.assert_not_called()
        self.audio.assert_not_called()
        self.send.assert_not_called()

    def test_confirm_consumed_before_synthesis_and_transfer(self):
        echo = prompt(self.line)
        events = b"OTHER_EVENT\n" + echo + b"INFO\r\n" + CONFIRM
        stream = io.BytesIO(events + b"AVATAR|END\n")
        session = demo.Session(self.sock, stream, "hero")

        def confirmed(text, *, api_key):
            self.sock.sendall.assert_called_once_with(echo)
            self.assertEqual(stream.tell(), len(events))
            return b"\x01\x02"

        self.synthesize.side_effect = confirmed
        self.assertTrue(session.speak(self.line, self.key, self.status, self.audio))
        self.synthesize.assert_called_once_with(self.line, api_key=self.key)
        self.audio.assert_called_once_with(b"\x01\x02")
        self.send.assert_called_once_with(self.sock, b"\x01\x02")
        self.assertNotIn(self.key, str(self.status.call_args_list))

    def test_cancel_and_dismiss_do_not_request_audio(self):
        for selection in (CANCEL, b"PROMPT_EVENT_SELECTED|-1\n"):
            with self.subTest(selection=selection):
                self.sock.reset_mock()
                self.assertFalse(self.speak(prompt(self.line) + selection))
                self.sock.sendall.assert_called_once_with(prompt(self.line))
                self.assert_no_audio()

    def test_cancel_then_confirm_only_sends_the_revised_line(self):
        revised = "変更しました。"
        events = prompt(self.line) + CANCEL + prompt(revised) + CONFIRM
        session = demo.Session(self.sock, io.BytesIO(events), "hero")
        self.assertFalse(session.speak(self.line, self.key, self.status))
        self.assert_no_audio()
        self.assertTrue(session.speak(revised, self.key, self.status))
        self.assertEqual(
            self.sock.sendall.call_args_list, [call(prompt(self.line)), call(prompt(revised))]
        )
        self.synthesize.assert_called_once_with(revised, api_key=self.key)
        self.send.assert_called_once_with(self.sock, self.synthesize.return_value)

    def test_rejects_unrelated_or_out_of_order_events(self):
        echo = prompt(self.line)
        invalid = {
            "early selection": CONFIRM + echo,
            "wrong prompt": prompt("別の台詞"),
            "duplicate prompt": echo + echo,
            "replaced prompt": echo + prompt("別の台詞"),
            "unknown choice": echo + b"PROMPT_EVENT_SELECTED|00\n",
            "model removed": echo + b"MODEL_EVENT_DELETE|hero\n",
            "avatar stopped": echo + b"AVATAR|END\n",
        }
        for case, events in invalid.items():
            with self.subTest(case=case), self.assertRaises(RuntimeError):
                self.speak(events + CONFIRM)
        self.assert_no_audio()

    def test_lost_connection_or_partial_selection_cannot_confirm(self):
        for events in (b"", prompt(self.line), prompt(self.line) + CONFIRM.rstrip()):
            with self.subTest(events=events), self.assertRaises(ConnectionError):
                self.speak(events)
        self.assert_no_audio()

    def test_timeout_waiting_for_choice_does_not_synthesize(self):
        with (
            patch("demo.time.monotonic", side_effect=[0, 0, 1, 122]),
            self.assertRaises(TimeoutError),
        ):
            self.speak(prompt(self.line) + CONFIRM)
        self.assert_no_audio()

    def test_synthesis_failure_never_transfers_audio(self):
        self.synthesize.side_effect = RuntimeError("failed request")
        with self.assertRaises(RuntimeError):
            self.speak(prompt(self.line) + CONFIRM)
        self.synthesize.assert_called_once_with(self.line, api_key=self.key)
        self.audio.assert_not_called()
        self.send.assert_not_called()

    def test_invalid_text_is_rejected_before_sending_a_prompt(self):
        for line in ("", "　 ", "あ" * 81, "a|b", "a\nb", "a\rb", "a\0b", "a\tb"):
            with self.subTest(line=line), self.assertRaises(ValueError):
                self.speak(b"", line)
        self.sock.sendall.assert_not_called()
        self.assert_no_audio()

    def test_full_width_space_and_eighty_characters_are_valid(self):
        line = "あ　" + "い" * 78
        self.assertTrue(self.speak(prompt(line) + CONFIRM, line))
        self.synthesize.assert_called_once_with(line, api_key=self.key)
