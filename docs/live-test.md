# Verify the integration in your own scene

[Setup in English](../README.md) · [日本語の手順](../README.ja.md)

1. Start with a working MMDAgent-EX scene. Register `waffle-tts` in its MDF and set `ANIWAFFLE_API_KEY` in the terminal that will launch the host.
2. Run `waffle-tts --list-voices` from the scene directory (prefix it with `./` on Unix or `.\` on Windows). Choose two different entries from the first column.
3. Adapt [voices.fst](../examples/voices.fst) to your scene's state and character. Use those two entries and a new sentence that you will recognize. Start MMDAgent-EX as described in the README.
4. Press **1** in the character window. Listen for the new sentence once. After `SYNTH_EVENT_STOP`, press **2**. The same words should sound like the second speaker. Each trigger sends one billable request. **3** sends the stop command.
5. If the character is silent, check for `WAFFLE_ERROR`. Confirm that the API key is available to the host and that Plugin_Audio can play sound on the system output.

The host forwards `SYNTH_START` to the adapter. For a Waffle voice the adapter requests speech, forwards the unmodified WAV using `SPEAK_START`, and reports the player's start and the end of both playback and speech processing. There is no recording step.

## Automated checks

`go test ./...` exercises voice selection, transport, WAV validation, cancellation, event order and cleanup without credentials. A manual [Test and package](https://github.com/NaryaAI/Aniwaffle-MMDAgent-EX/actions/workflows/test.yml) workflow run also launches the actual macOS and Linux hosts with an isolated scene. It expects a missing-key event and makes no speech request. To run that check on a local macOS or Linux desktop, use `sh tests/check-host.sh /path/to/Release` from a source checkout with Go installed.
