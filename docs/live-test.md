# Check live speech and lip sync

[Setup in English](../README.en.md) · [日本語のセットアップ](../README.md) · [Get an API key](https://aniwaffle.com/app/keys)

This exercise uses the regular bridge and a new line you type. It makes one billable speech request if you confirm once. It requires no audio file. Use a trusted desktop, a working default audio output and MMDAgent-EX 2.1 with Plugin_Remote.

## Start a session

Open a terminal in the extracted bridge folder alongside `demo.py`. Choose one of the following commands. Adjust the host folder to match your installation.

**Windows x64** · PowerShell, terminal input

```powershell
py -3 -IB demo.py --host "C:\Tools\MMDAgent-EX-x64-v2.1" --sample --online
```

**macOS** · Terminal, after [building the host](../README.en.md#build-on-macos)

```sh
python3 -IB demo.py --host "$HOME/MMDAgent-EX-2.1/Release" --sample --online
```

**Linux** · Graphical desktop, after [building the host](../README.en.md#build-on-ubuntu)

```sh
python3 -IB demo.py --host "$HOME/MMDAgent-EX-2.1/Release" --sample --online --gui
```

All three support terminal input. Add `--gui` for the Japanese input window if Python has Tk. Leave the terminal open. The robot appears first. Paste the key into the hidden **Aniwaffle API キー（非表示）** prompt in the terminal and press Enter. If the private environment already contains `ANIWAFFLE_API_KEY`, the prompt is skipped. Never put a key in the command itself.

## Try cancel, then hear a new line

1. Enter a line such as **雨が降っています。** in the terminal and press Enter. In the GUI, use **読み上げるセリフ** and click **MMDAgent-EX に送る**.
2. Check the preview in the **robot window**. Select **キャンセル**. Expect silence and a new input prompt. The speech service receives no request.
3. Enter a different sentence. Include something easy to recognize, such as a time or place you pick yourself. For example, change the number in **駅で七時に会いましょう。** Confirm that the robot window shows the revised text. Choose **Waffle で読み上げる** within two minutes.
4. Listen for the new words, spoken once in Maki's voice. Watch for the mouth to change shape during speech and settle at the end. A waveform in the input window shows the audio being sent. It cannot tell you whether you heard anything.
5. The terminal example exits after two turns, counting cancellations. Close the GUI when you finish.

If the prompt does not appear, bring MMDAgent-EX to the front. If the voice is silent, verify the default output in the same desktop session, then restart the bridge. If the voice plays but the face stays still, first try Meter with `--sample`, then check your [morph mapping](../README.en.md#other-launch-options). For HTTP errors, check access to the speech service. The bridge never retries a confirmed request automatically.

## What we observed

The sample uses the host's own lip estimation with four vowel morphs. The bridge sends audio, without phoneme timing data. Small mouth movements can persist during pauses. Watch the actual output when checking a new device or character.

| Desktop | Input and host | Playback check |
| --- | --- | --- |
| Windows Server 2022 x64 | Terminal, official v2.1 x64 build, native cancel then confirm | One live response, one playback on a virtual output. Mouth movement and return to rest observed. |
| Debian 12 x64 | Tk input window, X11 virtual display, v2.1 build | One live response. The PulseAudio monitor captured the whole line. Mouth movement and return to rest observed. |
| macOS 15, Apple silicon | v2.1 build, native cancel and confirm | Host checks with simulated synthesis. Live device playback remains unverified. |

The Windows and Linux observations used the bridge in [23090f4](https://github.com/NaryaAI/Aniwaffle-MMDAgent-EX/commit/23090f45c68507ebc89095c75e36b5e3b6985b21). Automated input exercised the regular UI. An audio monitor captured the host output on each machine. Neither test measures physical speaker latency. On Debian, the mouth first changed shape about 80 ms before speech. A separate check for a 35% increase in mouth area took about 340 ms after speech began, missing a 320 ms target. A rounded mouth can change height and width without a large increase in area.

## What automated checks cover

- `--check` loads the model and waits for the host. It exits before speech.
- `--wav` plays a local file. It skips the speech service.
- [CI](https://github.com/NaryaAI/Aniwaffle-MMDAgent-EX/actions/workflows/test.yml) checks the Python bridge and Windows package. A manual workflow run also builds the macOS and Linux hosts and exercises their prompts with simulated synthesis. The Linux job also runs [the Tk test](../tests/check_gui.py) to check double-click handling, cancellation, editing and resubmission. CI needs no Aniwaffle credentials.

For a bug report include the OS, MMDAgent-EX version, input method, selected output device and the first step that failed. Omit keys, private dialogue and unedited logs.
