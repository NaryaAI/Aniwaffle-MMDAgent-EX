# Aniwaffle × MMDAgent-EX

[日本語](README.md) · [Download the bridge](https://github.com/NaryaAI/Aniwaffle-MMDAgent-EX/archive/refs/heads/main.zip) · [Get an Aniwaffle API key](https://aniwaffle.com/app/keys) · [CI](https://github.com/NaryaAI/Aniwaffle-MMDAgent-EX/actions/workflows/test.yml)

Type a Japanese line and confirm it inside MMDAgent-EX 2.1. The character speaks with Maki, a Waffle Mono voice. This Python bridge sends the audio to the host's [Plugin_Remote](https://mmdagent-ex.dev/docs/remote-speech/) for playback and lip sync. It runs alongside the host without changing its speech menus or installation.

Use Python 3.10 or newer. There are no pip dependencies. The optional Japanese input window needs Tk. You need a desktop with OpenGL and an active default audio output. The sample includes [Meter](meter.py), an original 3D robot generated locally with four mouth morphs.

**Already have a key and MMDAgent-EX?** [Run the live test on Windows, macOS or Linux](docs/live-test.md). Use `--online` to speak a line you type. The bridge requests fresh audio after you confirm in MMDAgent-EX. No local speech file is required.

## Windows x64

1. Install [Python for Windows](https://www.python.org/downloads/windows/) with the Python launcher and Tcl/Tk, plus the [Visual C++ v14 x64 runtime](https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist).
2. Extract the [official MMDAgent-EX 2.1 x64 ZIP](https://github.com/mmdagent-ex/MMDAgent-EX/releases/download/v2.1/MMDAgent-EX-x64-v2.1.zip). Keep `MMDAgent-EX.exe`, `AppData`, `Plugins` and `DLLs64` together.
3. Extract the [bridge ZIP](https://github.com/NaryaAI/Aniwaffle-MMDAgent-EX/archive/refs/heads/main.zip) separately and double-click **Start.cmd** next to `demo.py`. Drag the folder containing `MMDAgent-EX.exe` into the terminal and press Enter. The bridge starts MMDAgent-EX for you.
4. Follow [Speak your first line](#speak-your-first-line) below.

Prefer PowerShell? From the folder containing `demo.py`, set the path to your extracted host and run these commands. Substitute `python` for `py -3` if you use a Python installation without the launcher.

```powershell
$Mmd = "C:\Tools\MMDAgent-EX-x64-v2.1"
py -3 -IB demo.py --host "$Mmd" --sample --check
py -3 -IB demo.py --host "$Mmd" --sample --online --gui
```

The first command loads Meter, prints `OK` after the host sends `AVATAR|START`, and exits without a key or playback. The second opens the interactive session. For terminal input, omit `--gui` from the second command. Type a line at each of the two prompts. Choose **キャンセル** on the first and **Waffle で読み上げる** on the second to try both paths. The two choices are in the robot window.

## macOS and Linux

Open a terminal next to `demo.py` in the extracted [bridge ZIP](https://github.com/NaryaAI/Aniwaffle-MMDAgent-EX/archive/refs/heads/main.zip). If you have already built [MMDAgent-EX v2.1](https://github.com/mmdagent-ex/MMDAgent-EX/releases/tag/v2.1), skip to [Start the bridge](#start-the-bridge).

### Build on macOS

Install Xcode Command Line Tools, [Homebrew](https://brew.sh/), Git and Python 3.10 or newer. The [build script](scripts/build-macos.sh) downloads and verifies the v2.1 archive in a new directory. It fixes a missing Cocoa window declaration, enables C++17 for Poco and links libpng to zlib. It refuses to modify an existing directory.

```sh
brew install cmake poco glew libjpeg re2 portaudio minizip libsndfile libsamplerate sox rabbitmq-c libomp librdkafka jpeg-turbo
sh scripts/build-macos.sh "$HOME/MMDAgent-EX-2.1"
```

For the input window, try `python3 -m tkinter`. Close the test window before starting the bridge. If your Homebrew Python lacks Tk, check `python3 --version` and add the matching Tk package. For example, Python 3.14 uses [`brew install python-tk@3.14`](https://formulae.brew.sh/formula/python-tk@3.14). The terminal version works without Tk.

### Build on Ubuntu

Install Git and Python 3.10 or newer. Review the dependencies from the [upstream build guide](https://mmdagent-ex.dev/docs/build/) before installing them. The optional input window also needs `python3-tk`.

```sh
git clone --depth 1 --branch v2.1 https://github.com/mmdagent-ex/MMDAgent-EX.git "$HOME/MMDAgent-EX-2.1" && (
  set -e
  cd "$HOME/MMDAgent-EX-2.1"
  cat requirements-linux.txt
  sudo apt-get update
  xargs -a requirements-linux.txt sudo apt-get install python3-tk libasound2-plugins
  cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
  cmake --build build --parallel 3 --target MMDAgent-EX Plugin_Remote
)
```

### Start the bridge

Keep `Release/MMDAgent-EX`, `Release/Plugins/Plugin_Remote.so` and `Release/AppData` together. If you used a different build directory, adjust the path below.

```sh
MMD="$HOME/MMDAgent-EX-2.1/Release"
python3 -IB demo.py --host "$MMD" --sample --check
python3 -IB demo.py --host "$MMD" --sample --online --gui
```

The first command checks connectivity without a key. The second starts an interactive session. Follow [Speak your first line](#speak-your-first-line) below. On macOS you can also run `sh Start.command` and drag in the Release folder. Omit `--gui` to run without Tk.

## Speak your first line

1. When the terminal shows **Aniwaffle API キー（非表示）**, paste your [Aniwaffle API key](https://aniwaffle.com/app/keys) and press Enter. The terminal hides the characters. You can also supply `ANIWAFFLE_API_KEY` through your private environment. Keep keys out of command lines, screenshots and project files.
2. Enter **こんにちは、聞こえますか？** in **読み上げるセリフ**. Click **MMDAgent-EX に送る**. This shows the line in the character window.
3. Choose **キャンセル** to skip the request. To hear it, send the line again and choose **Waffle で読み上げる** inside MMDAgent-EX. **Each confirmed line can incur charges.** You should hear Maki and see the robot's mouth move, then close.
4. Type another line, or close the input window to stop. The waveform represents outgoing audio. The bridge does not record your desktop or microphone.

## Other launch options

Replace the indicated arguments in the commands above. Run `python3 -IB demo.py --help` for all options.

| To | Change |
| --- | --- |
| Test playback and lip sync without an API key | Replace `--online --gui` with `--wav "voice.wav"`. Use a short spoken 16-bit integer PCM WAV, mono or stereo, 8–192 kHz, up to 64 MiB. |
| Skip Tk | Omit `--gui`. Enter two lines in the terminal or press Enter for each Japanese example. Confirm each line in the host. |
| Use your own character | Replace `--sample` with `--character "path/to/hero.pmd"`. Use a model you have permission to run. |
| Use your own control logic | See [integration details](#integration-details) and [connecting a scene](#connecting-a-scene). |

Keep textures next to the original model. Create `hero.pmd.shapemap` next to `hero.pmd` in UTF-8. Match the names on the right to your model's actual morphs.

```text
LIP_A あ
LIP_I い
LIP_U う
LIP_O お
```

### Connecting a scene

1. Merge [these settings](examples/remote.mdf) into a copy of the scene's MDF. Disable competing WebSocket connections, prompts and other controllers for this session.
2. Start the listener **first** with `python3 -IB demo.py --existing --alias 0 --online --gui` (use `py -3` on Windows). Replace `0` with your model alias.
3. Within 120 seconds launch MMDAgent-EX with your scene. Press Enter in the terminal when the character appears, then follow the key prompt. The client connects to `127.0.0.1:39393`. To change ports, set both `--port` and `Plugin_Remote_Port` in the MDF. You manage this host's lifetime.

## Integration details

- [host.py](host.py) stages a temporary copy of the executable, AppData, Plugin_Remote and required bundled libraries. It binds the listener on loopback and keeps the API key out of the child environment. The model stays beside its textures. Automatic mode starts and stops its own process.
- [demo.py](demo.py) manages the [TCP session](https://mmdagent-ex.dev/docs/remote-tcpip/). It loads the model, sends `__AV_START` and `__AV_SETMODEL`, then waits for `AVATAR|START`. To replace the input UI, use `Session.speak(line, key, status_callback)` on a started session. Use one line of 1–80 characters without a pipe or newline.
- Before synthesis, the bridge checks for the exact prompt echo followed by choice 0. The host sees each line before confirmation and may log it. The local port is unauthenticated. Use a trusted machine and scene.
- [waffle.py](waffle.py) sends one HTTPS POST to `https://aniwaffle.com/v1/audio/speech` per confirmed line with model `waffle:0.1-preview`, voice `builtin_voice_051` and WAV output. There are no automatic retries, redirects or model changes. It converts the WAV to signed 16-bit little-endian mono PCM at 16 kHz and sends `SNDFILE`, length-prefixed `SND` blocks and `SNDBRKS`. The host estimates mouth motion from audio. Playback completion is timed locally because this protocol has no per-clip completion acknowledgement.

## Troubleshooting and tests

| Symptom | What to check |
| --- | --- |
| Host exits or connection times out | Start the original build on its own. Check the complete release, runtime libraries and graphics driver. If temporary executables are blocked, use your own scene. |
| Missing Tk or no input window | Check `python3 -m tkinter` or use the terminal without `--gui`. The API key prompt appears in the terminal before the input window. |
| No sound or mouth motion | Select the default output device before launch. On Windows Remote Desktop, enable audio redirection when connecting. Test a short speech WAV. Check the morph names, model alias and `AppData/Julius`. |
| HTTP error | Check the key, access to the model, available balance and network. Never share the key. |

Run `python3 -B -m unittest discover -s tests` (Windows `py -3 -B -m unittest discover -s tests`). Tests use local sockets and mocked API responses. CI also stages the checksum-verified Windows x64 distribution. On a desktop, run `python3 -IB tests/check_desktop.py --host "$MMD"` (PowerShell `py -3 -IB tests/check_desktop.py --host "$Mmd"`) to exercise the real host’s cancel and confirm buttons. It mocks synthesis and audio transfer. For a complete check with a new line and the real speech service, follow the [live test and platform results](docs/live-test.md). Small mouth movements may persist in pauses between words.

[MIT](LICENSE) covers this bridge and Meter. MMDAgent-EX, third-party models, dependencies and the Aniwaffle service have separate terms.
