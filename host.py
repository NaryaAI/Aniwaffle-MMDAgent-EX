"""Launch MMDAgent-EX 2.1 with isolated settings and only Plugin_Remote."""

import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path

_WINDOWS_FILES = ("Plugins/Plugin_Remote.dll", "DLLs64/samplerate.dll", "DLLs64/sndfile.dll")
_SAMPLE_VIEW = """full_screen=false
show_fps=false
show_button=false
show_caption=false
display_comment_time=0
use_shadow=false
use_shadow_mapping=false
parallel_skinning_numthreads=1
campus_color=0.085,0.125,0.2
camera_transition=0,10,0
camera_distance=32
camera_fovy=16
bullet_fps=45
use_cartoon_rendering=false
"""


def choose(path, prompt):
    if path is None:
        value = input(prompt + " をドラッグして Return > ").strip()
        # Explorer quotes paths with spaces. POSIX shlex would eat backslashes.
        if sys.platform == "win32":
            if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
                value = value[1:-1]
        elif value and not Path(value).expanduser().exists():
            parts = shlex.split(value)
            if len(parts) != 1:
                raise ValueError("パスを一つずつ指定してください。")
            value = parts[0]
        if not value:
            raise ValueError("パスを指定してください。")
        path = value
    return Path(path).expanduser().resolve()


def _runtime_files(executable):
    if executable.suffix.lower() != ".exe":
        return ("Plugins/Plugin_Remote.so",)
    # Some trusted Windows installations use the app-local VC++ runtime.
    runtime = ("msvcp140.dll", "vcomp140.dll", "vcruntime140.dll", "vcruntime140_1.dll")
    return _WINDOWS_FILES + tuple(name for name in runtime if (executable.parent / name).is_file())


def windows_audio_missing():
    """A Windows service session may connect successfully with no playback device."""
    if sys.platform != "win32":
        return False
    import ctypes

    return ctypes.windll.winmm.waveOutGetNumDevs() == 0


def check_inputs(host, character):
    windows = sys.platform == "win32"
    name = "MMDAgent-EX.exe" if windows else "MMDAgent-EX"
    executable = choose(host, f"MMDAgent-EX 2.1 の {name} を含むフォルダ")
    if executable.is_dir():
        if sys.platform == "darwin" and executable.suffix.lower() == ".app":
            executable = executable / "Contents" / "MacOS"
        executable /= name
    if (
        executable.name.lower() != name.lower()
        or not executable.is_file()
        or (not windows and not os.access(executable, os.X_OK))
    ):
        raise ValueError(f"MMDAgent-EX 2.1 の実行ファイル {name} を確認してください。")
    for item in ("AppData/Julius/jconf_phone.txt", *_runtime_files(executable)):
        if not (executable.parent / item).is_file():
            raise ValueError(f"{name} と同じフォルダに {item} が必要です。")
    model = choose(character, "使用許可のあるキャラクターの .pmd")
    # The entire absolute path is sent as one field in a line-based message.
    if (
        not model.is_file()
        or model.suffix.lower() != ".pmd"
        or "|" in str(model)
        or not str(model).isprintable()
    ):
        raise ValueError("有効な .pmd を選択してください（| と改行は使用不可）。")
    shapes = Path(str(model) + ".shapemap")
    if not shapes.is_file():
        raise ValueError("モデルの隣に .pmd.shapemap が必要です。")
    mapped = re.findall(r"(?m)^\s*LIP_([AIUO])[ \t]+\S+", shapes.read_text(encoding="utf-8-sig"))
    if set(mapped) != set("AIUO"):
        raise ValueError(".shapemap に LIP_A / LIP_I / LIP_U / LIP_O が必要です。")
    return executable, model


def stage(root, executable, model, port, sample=False):
    """The model stays at its original path, beside its textures and shapemap."""
    release = root / "Release"
    # v2.1 looks up settings next to the real binary. Never link the installation.
    for name in (executable.name, *_runtime_files(executable)):
        dest = release / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(executable.parent / name, dest)
    shutil.copytree(executable.parent / "AppData", release / "AppData")
    # The initial window is created before the content MDF is loaded.
    system = "window_size=540,540\n"
    if sample:
        system += "max_multi_sampling=0\n"
    (release / "MMDAgent-EX.mdf").write_text(system, encoding="utf-8")
    mdf = root / "session.mdf"
    settings = f"""http_server=false
use_stdinout=false
disablePlugin=ALL
enablePlugin=Remote
Plugin_Remote_EnableServer=false
Plugin_Remote_EnableClient=true
Plugin_Remote_Hostname=127.0.0.1
Plugin_Remote_Port={port}
Plugin_Remote_AllLog=false
Plugin_Remote_EnableLocalLipsync=false
Plugin_Remote_EnableLocalPassthrough=false
"""
    mdf.write_text(settings + (_SAMPLE_VIEW if sample else ""), encoding="utf-8")
    return release / executable.name, mdf


def _environment(root):
    # Pass only runtime requirements. In particular, never inherit API keys.
    names = ["PATH", "LANG", "LC_CTYPE", "LC_ALL"]
    if sys.platform == "win32":
        names = ["SYSTEMROOT", "WINDIR"]
    elif sys.platform == "darwin":
        names += ["DYLD_LIBRARY_PATH", "DYLD_FALLBACK_LIBRARY_PATH"]
    elif sys.platform.startswith("linux"):
        names += [
            "DISPLAY",
            "XAUTHORITY",
            "LD_LIBRARY_PATH",
            "XDG_RUNTIME_DIR",
            "PULSE_SERVER",
            "PULSE_COOKIE",
            "ALSA_CONFIG_PATH",
            "ALSA_PLUGIN_DIR",
        ]
    env = {name: os.environ[name] for name in names if name in os.environ}
    env.update(
        HOME=str(root),
        TMPDIR=str(root),
        TMP=str(root),
        TEMP=str(root),
        MMDAgentContentDir=str(root / "history"),
    )
    if sys.platform == "win32":
        system = Path(env.get("SYSTEMROOT", r"C:\Windows"))
        env.update(
            USERPROFILE=str(root),
            APPDATA=str(root),
            LOCALAPPDATA=str(root),
            PATH=f"{root / 'Release' / 'DLLs64'};{system / 'System32'};{system}",
        )
    elif sys.platform.startswith("linux") and "XAUTHORITY" not in env and "HOME" in os.environ:
        # Xlib normally reads this from HOME, which now points at the session.
        env["XAUTHORITY"] = str(Path(os.environ["HOME"]) / ".Xauthority")
    return env


@contextmanager
def launch(executable, model, port, sample=False):
    with tempfile.TemporaryDirectory(prefix="waffle-mono-") as tmp:
        root = Path(tmp).resolve()
        binary, mdf = stage(root, executable, model, port, sample=sample)
        with subprocess.Popen(
            [binary, mdf],
            cwd=root,
            env=_environment(root),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        ) as process:
            try:
                yield process
            finally:
                if process.poll() is None:
                    process.terminate()
                    try:
                        process.wait(timeout=3)
                    except subprocess.TimeoutExpired:
                        process.kill()


def accept(server, process):
    deadline = time.monotonic() + 120
    server.settimeout(0.5)
    while time.monotonic() < deadline:
        if process is not None and (result := process.poll()) is not None:
            if sys.platform == "win32" and result & 0xFFFFFFFF == 0xC0000135:
                raise RuntimeError(
                    "Missing DLL. Check the Visual C++ v14 x64 runtime and the complete x64 release."
                )
            raise RuntimeError(
                f"MMDAgent-EX が終了しました（{result}）。Release とプラグインを確認してください。"
            )
        try:
            return server.accept()[0]
        except TimeoutError:
            continue
    raise TimeoutError("Plugin_Remote から接続がありません。")
