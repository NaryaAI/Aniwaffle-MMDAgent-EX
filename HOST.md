# MMDAgent-EX 2.1 host setup

[日本語](README.md) · [English](README.en.md) · [Upstream build instructions](https://mmdagent-ex.dev/docs/build/)

Skip these steps if your existing host provides the four plugins below. This repository contains the TTS adapter. Use your own model and scene.

| Plugin | Role |
| --- | --- |
| AnyScript | Launches the adapter and forwards messages |
| VIManager | Reads the scene's FST |
| Remote | Handles `SPEAK_START` and estimates lip movement |
| Audio | Plays the original audio and reports player events |

Check your plugin settings, particularly scenes using `disablePlugin=ALL`. Keep other plugins that your project needs. Avoid duplicate registrations of the adapter or simultaneous speech engines on the same character.

## Windows x64

Extract the [upstream x64 ZIP](https://github.com/mmdagent-ex/MMDAgent-EX/releases/download/v2.1/MMDAgent-EX-x64-v2.1.zip) without separating the executable from `AppData`, `Plugins` and `DLLs64`. Use the [Visual C++ x64 runtime](https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist) and a working default audio output.

## macOS

With Xcode Command Line Tools, Homebrew and Git installed, run these commands from a [source checkout](https://github.com/NaryaAI/Aniwaffle-MMDAgent-EX/archive/refs/heads/main.zip).

```sh
brew install cmake poco glew libjpeg re2 portaudio minizip libsndfile libsamplerate sox rabbitmq-c libomp librdkafka jpeg-turbo
sh scripts/build-macos.sh "$HOME/MMDAgent-EX-2.1"
```

The [script](scripts/build-macos.sh) uses a fresh directory, verifies the upstream source archive and adjusts v2.1 for modern Cocoa, Poco and zlib. It removes the AGL link flag on SDKs without that framework. It builds the host and the four plugins listed above.

## Ubuntu

```sh
git clone --depth 1 --branch v2.1 https://github.com/mmdagent-ex/MMDAgent-EX.git "$HOME/MMDAgent-EX-2.1"
cd "$HOME/MMDAgent-EX-2.1"
cat requirements-linux.txt
sudo apt-get update
xargs -a requirements-linux.txt sudo apt-get install sox libsox-fmt-all
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build --parallel 3 --target MMDAgent-EX Plugin_AnyScript Plugin_VIManager Plugin_Remote Plugin_Audio
```

On macOS and Linux, leave the executable, `AppData` and `Plugins` together in `Release`. Check `play --version` in the terminal used to start MMDAgent-EX. For the adapter setup, return to the scene folder and [connect your scene](README.en.md#2-connect-an-existing-scene).
