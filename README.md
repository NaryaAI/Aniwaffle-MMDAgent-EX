# Aniwaffle TTS for MMDAgent-EX

[日本語](README.ja.md) · [Download](https://github.com/NaryaAI/Aniwaffle-MMDAgent-EX/releases/latest) · [Get an API key](https://aniwaffle.com/app/keys?utm_source=github&utm_medium=referral&utm_campaign=integration-mmdagent-ex-en) · [Voice IDs](https://aniwaffle.com/docs/voices?utm_source=github&utm_medium=referral&utm_campaign=integration-mmdagent-ex-en) · [Verify two voices in your scene](docs/live-test.md)

Keep your character, scene and dialogue. After setup, switch to Waffle Mono by changing the **voice field** of a standard MMDAgent-EX `SYNTH_START` message.

```diff
- KEY|1 SYNTH_START|0|mei_voice_normal|こんにちは、聞こえますか？
+ KEY|1 SYNTH_START|0|waffle:builtin_voice_051|こんにちは、聞こえますか？
```

Use **any Aniwaffle voice your API key can access**, including built-in voices and voices cloned in your workspace. The field is `waffle:` followed by the full voice ID. The example ID is only one choice. No Python, separate UI or pre-generated speech is required.

## 1. Get the executable

Download the ZIP for your platform from the [latest release](https://github.com/NaryaAI/Aniwaffle-MMDAgent-EX/releases/latest). Extract it and copy the executable into the folder containing your scene's `.mdf`.

| Platform | Download | Executable |
| --- | --- | --- |
| Windows x64 | [`waffle-tts-windows-amd64.zip`](https://github.com/NaryaAI/Aniwaffle-MMDAgent-EX/releases/latest/download/waffle-tts-windows-amd64.zip) | `waffle-tts.exe` |
| macOS, Apple silicon | [`waffle-tts-darwin-arm64.zip`](https://github.com/NaryaAI/Aniwaffle-MMDAgent-EX/releases/latest/download/waffle-tts-darwin-arm64.zip) | `waffle-tts` |
| macOS, Intel | [`waffle-tts-darwin-amd64.zip`](https://github.com/NaryaAI/Aniwaffle-MMDAgent-EX/releases/latest/download/waffle-tts-darwin-amd64.zip) | `waffle-tts` |
| Linux x64 / ARM64 | [`waffle-tts-linux-amd64.zip`](https://github.com/NaryaAI/Aniwaffle-MMDAgent-EX/releases/latest/download/waffle-tts-linux-amd64.zip) / [`waffle-tts-linux-arm64.zip`](https://github.com/NaryaAI/Aniwaffle-MMDAgent-EX/releases/latest/download/waffle-tts-linux-arm64.zip) | `waffle-tts` |

You can also [download the source](https://github.com/NaryaAI/Aniwaffle-MMDAgent-EX/archive/refs/heads/main.zip). With Go 1.23 or newer, run `go build -o waffle-tts.exe .` on Windows or `go build -o waffle-tts .` on macOS/Linux. The adapter uses the Go standard library. The downloads are unsigned. [SHA256SUMS](https://github.com/NaryaAI/Aniwaffle-MMDAgent-EX/releases/latest/download/SHA256SUMS) lists their checksums. If your system requires a trusted local build, use the source.

## 2. Connect an existing scene

Use a trusted [MMDAgent-EX 2.1 installation](https://github.com/mmdagent-ex/MMDAgent-EX/releases/tag/v2.1) with **AnyScript**, **Remote**, **Audio** and **VIManager** enabled. VIManager runs your `.fst`. On macOS and Linux install SoX so that `play` is available. See [host setup](HOST.md) if a plugin is missing.

Add **one** command to the scene's `.mdf`. Use the line for your OS.

**Windows** ([settings](examples/windows.mdf))

```ini
Plugin_AnyScript_Command=waffle-tts.exe
```

**macOS / Linux** ([settings](examples/unix.mdf))

```ini
Plugin_AnyScript_Command=./waffle-tts
```

If another script already uses that slot, use an unused numbered slot such as `Plugin_AnyScript_Command1`. Keep `Plugin_AnyScript_AllLog=false` and `Plugin_Remote_Speak_16k=false` (the defaults). The latter lets Plugin_Audio report playback events. This integration needs no listening port or socket configuration.

## 3. Set the key and choose a voice

Open a terminal in the scene directory. Keep it open for the next step. Use the [API key](https://aniwaffle.com/app/keys?utm_source=github&utm_medium=referral&utm_campaign=integration-mmdagent-ex-en) from the workspace that owns the voice. Skip the key prompt command if `ANIWAFFLE_API_KEY` is already set.

**Windows PowerShell**

```powershell
$env:ANIWAFFLE_API_KEY = [System.Net.NetworkCredential]::new('', (Read-Host 'Aniwaffle API key' -AsSecureString)).Password
.\waffle-tts.exe --list-voices
```

**macOS / Linux** (Bash or Zsh)

```bash
chmod +x ./waffle-tts
export ANIWAFFLE_API_KEY="$(bash -c 'read -rs -p "Aniwaffle API key: " key </dev/tty && printf %s "$key"')"
echo
./waffle-tts --list-voices
```

The command calls [GET /v1/voices](https://aniwaffle.com/docs/api-voices?utm_source=github&utm_medium=referral&utm_campaign=integration-mmdagent-ex-en) and prints the **ready-to-paste voice field** followed by the display name. Copy the first column for the voice you want. You can also copy an ID in Studio and add the `waffle:` prefix yourself. A display name alone will not work. There is no built-in voice allowlist or fallback to a different speaker.

## 4. Run your scene

Find a line in your `.fst` that speaks after the character has loaded. Replace the voice field as shown above. Keep the existing model alias, text and trigger. To try two voices on different keys, adapt [voices.fst](examples/voices.fst) to your scene's idle state and alias.

Start the host from the **same terminal**. Replace the host path and `main.mdf` with your own.

```powershell
& 'C:\Tools\MMDAgent-EX-x64-v2.1\MMDAgent-EX.exe' '.\main.mdf'
```

```bash
"$HOME/MMDAgent-EX-2.1/Release/MMDAgent-EX" ./main.mdf
```

Focus the character window and use the scene's trigger. In the example, press **1**. The host speaks once with the chosen voice. Every accepted Waffle command requests fresh speech and may incur charges. A scene can issue messages automatically. Only run trusted scenes and plugins while your key is in the environment. Keep keys out of scene files, arguments, screenshots and source control.

## Integration contract

- The official [AnyScript submodule](https://mmdagent-ex.dev/docs/submodule/) runs the executable and connects it to the [speech message queue](https://mmdagent-ex.dev/docs/tts-test/). It ignores voice fields without the `waffle:` prefix. Keep aliases and voice IDs free of spaces, newlines and `|`.
- A matching message sends one [speech request](https://aniwaffle.com/docs/openai-compatible?utm_source=github&utm_medium=referral&utm_campaign=integration-mmdagent-ex-en) with the selected ID and model `waffle:0.1-preview`. There are no automatic retries. The mono PCM WAV must be shorter than 60 seconds. Split longer dialogue at sentence boundaries.
- The adapter passes the original WAV to [SPEAK_START](https://mmdagent-ex.dev/docs/sound/) through a temporary file. MMDAgent-EX owns playback and lip motion. On normal completion the file is removed after both playback and speech processing end. The adapter emits `SYNTH_EVENT_START|0` on the player's start event and `SYNTH_EVENT_STOP|0` after both stop events. Substitute your model alias for `0`.
- `SYNTH_STOP|0` cancels the pending request or stops playback. It cannot undo a request already processed by the service. A new line for the same alias interrupts the previous one. The host has one speech player, so serialize different characters. Avoid overlapping other `SPEAK_START` calls or competing speech engines.
- Handle `WAFFLE_ERROR|0|reason` in your scenario, especially if it waits for a start event. A failed request never starts playback. Examples include `missing_api_key`, `http_401`, `http_429`, `busy` and `timeout`.

## Troubleshooting

| Symptom | Check |
| --- | --- |
| Nothing happens | Verify the four plugins, model alias and FST trigger. AnyScript needs the executable, not the ZIP. Launch from the directory containing the scene. |
| Voice missing or rejected | Run `--list-voices` with the same key. Paste the entire first column and check workspace permissions. |
| No sound or no stop event | Check the system output, Plugin_Audio, SoX on Unix and the two default settings in step 2. |
| The character's mouth behaves unexpectedly | Check the model's lip mapping and host settings. Lip movement is estimated by the host. |

For diagnostics, append ` --trace events.log` to the AnyScript command, using a new filename. The log contains timestamps, aliases, events and safe error codes. The host itself may log dialogue and temporary paths. Run `go test ./...` to test without credentials.

[MIT](LICENSE) covers this adapter. MMDAgent-EX and Aniwaffle have their own terms.
