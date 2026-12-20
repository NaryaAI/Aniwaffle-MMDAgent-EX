"""Exercise the desktop layouts and subprocess boundary without running a host."""

import os
import socket
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import host


class HostTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.release = self.root / "Test Release"
        self.model = self.root / "My Characters" / "テスト.pmd"
        self.model.parent.mkdir()
        self.model.touch()
        self.model.with_name("private.txt").touch()
        self.shapes = Path(str(self.model) + ".shapemap")
        self.shapes.write_text("LIP_A a\nLIP_I i\nLIP_U u\nLIP_O o\n", encoding="utf-8-sig")

    def install(self, windows=False):
        name = "MMDAgent-EX.exe" if windows else "MMDAgent-EX"
        files = [name, "AppData/Julius/jconf_phone.txt", "MMDAgent-EX.mdf", "site"]
        if windows:
            files += [
                "Plugins/Plugin_Remote.dll",
                "Plugins/Plugin_Audio.dll",
                "DLLs64/samplerate.dll",
                "DLLs64/sndfile.dll",
                "DLLs64/other.dll",
            ]
        else:
            files += ["Plugins/Plugin_Remote.so", "Plugins/Plugin_Audio.so"]
        for item in files:
            path = self.release / item
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(item, encoding="utf-8")
        binary = self.release / name
        binary.chmod(0o755)
        return binary

    @patch("host.sys.platform", "win32")
    def test_windows_drag_and_drop_and_staging(self):
        exe = self.install(windows=True)
        with patch("builtins.input", side_effect=[f'"{self.release}"', f'"{self.model}"']):
            self.assertEqual(host.check_inputs(None, None), (exe, self.model))
        self.assertEqual(host.check_inputs(exe, self.model), (exe, self.model))
        folder = self.root / "Session"
        binary, mdf = host.stage(folder, exe, self.model, 43123, sample=True)
        self.assertEqual(binary, folder / "Release" / exe.name)
        self.assertEqual(
            {
                p.relative_to(binary.parent).as_posix()
                for p in binary.parent.rglob("*")
                if p.is_file()
            },
            {
                "MMDAgent-EX.exe",
                "MMDAgent-EX.mdf",
                "AppData/Julius/jconf_phone.txt",
                "Plugins/Plugin_Remote.dll",
                "DLLs64/samplerate.dll",
                "DLLs64/sndfile.dll",
            },
        )
        self.assertFalse(any(p.is_symlink() for p in folder.rglob("*")))
        self.assertFalse((folder / "character").exists())
        self.assertFalse(list(folder.rglob("private.txt")))
        settings = mdf.read_text(encoding="utf-8").splitlines()
        for option in (
            "disablePlugin=ALL",
            "enablePlugin=Remote",
            "http_server=false",
            "Plugin_Remote_EnableClient=true",
            "Plugin_Remote_EnableServer=false",
            "Plugin_Remote_Port=43123",
            "Plugin_Remote_Hostname=127.0.0.1",
            "Plugin_Remote_AllLog=false",
            "Plugin_Remote_EnableLocalLipsync=false",
            "Plugin_Remote_EnableLocalPassthrough=false",
            "camera_distance=32",
            "camera_fovy=16",
            "camera_transition=0,10,0",
        ):
            self.assertIn(option, settings)
        self.assertNotIn("log_file", mdf.read_text(encoding="utf-8"))
        self.assertEqual((self.release / "MMDAgent-EX.mdf").read_bytes(), b"MMDAgent-EX.mdf")
        self.assertIn("window_size=540,540", binary.with_suffix(".mdf").read_text(encoding="utf-8"))

    @patch("host.sys.platform", "win32")
    def test_app_local_runtime_only_copies_known_dependencies(self):
        exe = self.install(windows=True)
        for name in (
            "msvcp140.dll",
            "vcomp140.dll",
            "vcruntime140.dll",
            "vcruntime140_1.dll",
            "extra.dll",
        ):
            (exe.parent / name).write_bytes(b"test")
        binary, _ = host.stage(self.root / "Session", exe, self.model, 43123)
        self.assertEqual((binary.parent / "vcomp140.dll").read_bytes(), b"test")
        self.assertFalse((binary.parent / "extra.dll").exists())

    @patch("host.sys.platform", "win32")
    def test_windows_incomplete_release_reports_missing_file(self):
        self.install(windows=True)
        for name in (
            "MMDAgent-EX.exe",
            "Plugins/Plugin_Remote.dll",
            "DLLs64/samplerate.dll",
            "DLLs64/sndfile.dll",
            "AppData/Julius/jconf_phone.txt",
        ):
            with self.subTest(name=name):
                file = self.release / name
                file.unlink()
                with self.assertRaises(ValueError) as err:
                    host.check_inputs(self.release, self.model)
                self.assertIn(name, str(err.exception))
                file.touch()

    @patch("host.sys.platform", "darwin")
    def test_mac_app_needs_a_complete_runtime(self):
        bundle = self.root / "MMDAgent-EX.app"
        self.release = bundle / "Contents" / "MacOS"
        self.release.mkdir(parents=True)
        with self.assertRaises(ValueError):
            host.check_inputs(bundle, self.model)
        exe = self.install()
        self.assertEqual(host.check_inputs(bundle, self.model), (exe, self.model))

    def test_launch_isolated_and_cleaned_up_on_all_platforms(self):
        for system in ("win32", "darwin", "linux"):
            with self.subTest(system=system), patch("host.sys.platform", system):
                win = system == "win32"
                exe = self.install(windows=win)
                self.assertEqual(host.check_inputs(self.release, self.model), (exe, self.model))
                env = {
                    "SYSTEMROOT": "Windows",
                    "DYLD_LIBRARY_PATH": "test-mac-lib",
                    "LD_LIBRARY_PATH": "test-linux-lib",
                    "DISPLAY": ":7",
                    "PULSE_SERVER": "local-test",
                    "ANIWAFFLE_API_KEY": "not-a-key",
                    "UNRELATED": "private",
                    "MMDAgentContentDir": "old-history",
                }
                with (
                    patch.dict(os.environ, env, clear=True),
                    patch("host.subprocess.Popen") as popen,
                ):
                    proc = popen.return_value.__enter__.return_value
                    proc.poll.return_value = None
                    with host.launch(exe, self.model, 41783) as child:
                        self.assertIs(child, proc)
                        ((binary, mdf),) = popen.call_args.args
                        options = popen.call_args.kwargs
                        root = options["cwd"]
                        self.assertNotEqual(binary, exe)
                        self.assertEqual(binary.read_bytes(), exe.read_bytes())
                        self.assertNotIn("camera_distance", mdf.read_text(encoding="utf-8"))
                        self.assertEqual(options["stdin"], subprocess.DEVNULL)
                        child_env = options["env"]
                        self.assertNotIn("ANIWAFFLE_API_KEY", child_env)
                        self.assertNotIn("UNRELATED", child_env)
                        self.assertEqual(child_env["MMDAgentContentDir"], str(root / "history"))
                        for name in ("HOME", "TMPDIR", "TEMP", "TMP"):
                            self.assertEqual(child_env[name], str(root))
                        if win:
                            self.assertIn(str(binary.parent / "DLLs64"), child_env["PATH"])
                            self.assertEqual(child_env["SYSTEMROOT"], "Windows")
                            self.assertEqual(child_env["USERPROFILE"], str(root))
                        else:
                            self.assertTrue(os.access(binary, os.X_OK))
                            self.assertTrue((binary.parent / "Plugins/Plugin_Remote.so").is_file())
                            self.assertFalse((binary.parent / "Plugins/Plugin_Audio.so").exists())
                            if system == "darwin":
                                self.assertEqual(child_env["DYLD_LIBRARY_PATH"], "test-mac-lib")
                            else:
                                self.assertEqual(child_env["LD_LIBRARY_PATH"], "test-linux-lib")
                                self.assertEqual(child_env["PULSE_SERVER"], "local-test")
                                self.assertEqual(child_env["DISPLAY"], ":7")
                    proc.terminate.assert_called_once_with()
                    proc.wait.assert_called_once_with(timeout=3)
                    self.assertFalse(root.exists())

    @patch("host.sys.platform", "linux")
    def test_startup_failure_cleans_up(self):
        exe = self.install()
        with (
            patch("host.subprocess.Popen", side_effect=OSError("unavailable")) as popen,
            self.assertRaises(OSError),
            host.launch(exe, self.model, 43210),
        ):
            self.fail("launch succeeded")
        self.assertFalse(popen.call_args.kwargs["cwd"].exists())

    @patch("host.sys.platform", "linux")
    def test_bad_or_missing_shapemap(self):
        exe = self.install()
        self.shapes.write_text("LIP_A a\nLIP_U u\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "LIP_I"):
            host.check_inputs(exe, self.model)
        self.shapes.unlink()
        with self.assertRaisesRegex(ValueError, "shapemap"):
            host.check_inputs(exe, self.model)

    @unittest.skipIf(os.name == "nt", "Windows filesystems already disallow |")
    @patch("host.sys.platform", "linux")
    def test_protocol_separator_in_parent_directory_rejected(self):
        exe = self.install()
        folder = self.model.parent.rename(self.root / "model|folder")
        with self.assertRaisesRegex(ValueError, "pmd"):
            host.check_inputs(exe, folder / self.model.name)

    @patch("host.sys.platform", "win32")
    def test_windows_missing_runtime(self):
        server, process = Mock(), Mock()
        process.poll.return_value = 0xC0000135
        with self.assertRaisesRegex(RuntimeError, "Visual C"):
            host.accept(server, process)
        server.accept.assert_not_called()

    def test_accept_stops_if_host_exits(self):
        server, process = Mock(), Mock()
        process.poll.side_effect = [None, 1]
        server.accept.side_effect = socket.timeout
        with self.assertRaises(RuntimeError):
            host.accept(server, process)
        server.accept.assert_called_once_with()
