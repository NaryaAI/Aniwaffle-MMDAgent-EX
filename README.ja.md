# Aniwaffle TTS for MMDAgent-EX

[English](README.md) · [ダウンロード](https://github.com/NaryaAI/Aniwaffle-MMDAgent-EX/releases/latest) · [API キーを取得](https://aniwaffle.com/app/keys?utm_source=github&utm_medium=referral&utm_campaign=integration-mmdagent-ex-ja) · [音声 ID について](https://aniwaffle.com/docs/voices?utm_source=github&utm_medium=referral&utm_campaign=integration-mmdagent-ex-ja) · [シーンで音声を切り替えて確認する](docs/live-test.md)

既存の MMDAgent-EX 2.1 のキャラクターに Waffle Mono で話してもらうための音声合成モジュールです。初期設定を済ませたら、いつもの `.fst` で **音声名だけ** を変更します。

```diff
- KEY|1 SYNTH_START|0|mei_voice_normal|こんにちは、聞こえますか？
+ KEY|1 SYNTH_START|0|waffle:builtin_voice_051|こんにちは、聞こえますか？
```

音声名は **`waffle:` ＋ Aniwaffle の音声 ID** です。API キーから利用できる音声をすべて指定できます。組み込み音声も、自分のワークスペースでクローンした音声も同じ書き方です。キャラクター、セリフ、発話のタイミングは既存のシナリオをそのまま使えます。Python、専用の入力画面、事前に用意した音声ファイルは不要です。

## 1. 実行ファイルを置く

[最新リリース](https://github.com/NaryaAI/Aniwaffle-MMDAgent-EX/releases/latest) から使用環境に合った ZIP をダウンロードします。解凍して、実行ファイルをシーンの `.mdf` と同じフォルダに置きます。

| 環境 | ダウンロードするファイル | 実行ファイル |
| --- | --- | --- |
| Windows x64 | [`waffle-tts-windows-amd64.zip`](https://github.com/NaryaAI/Aniwaffle-MMDAgent-EX/releases/latest/download/waffle-tts-windows-amd64.zip) | `waffle-tts.exe` |
| macOS、Apple シリコン | [`waffle-tts-darwin-arm64.zip`](https://github.com/NaryaAI/Aniwaffle-MMDAgent-EX/releases/latest/download/waffle-tts-darwin-arm64.zip) | `waffle-tts` |
| macOS、Intel | [`waffle-tts-darwin-amd64.zip`](https://github.com/NaryaAI/Aniwaffle-MMDAgent-EX/releases/latest/download/waffle-tts-darwin-amd64.zip) | `waffle-tts` |
| Linux x64 / ARM64 | [`waffle-tts-linux-amd64.zip`](https://github.com/NaryaAI/Aniwaffle-MMDAgent-EX/releases/latest/download/waffle-tts-linux-amd64.zip) / [`waffle-tts-linux-arm64.zip`](https://github.com/NaryaAI/Aniwaffle-MMDAgent-EX/releases/latest/download/waffle-tts-linux-arm64.zip) | `waffle-tts` |

自分でビルドする場合は [ソース ZIP](https://github.com/NaryaAI/Aniwaffle-MMDAgent-EX/archive/refs/heads/main.zip) を解凍します。Go 1.23 以降で、Windows は `go build -o waffle-tts.exe .`、macOS と Linux は `go build -o waffle-tts .` を実行してください。Go の標準ライブラリだけを使います。配布バイナリは未署名です。チェックサムは [SHA256SUMS](https://github.com/NaryaAI/Aniwaffle-MMDAgent-EX/releases/latest/download/SHA256SUMS) にあります。実行に制限がある場合はローカルでビルドできます。

## 2. シーンに登録する

[MMDAgent-EX 2.1](https://github.com/mmdagent-ex/MMDAgent-EX/releases/tag/v2.1) で **AnyScript、Remote、Audio、VIManager** を有効にします。VIManager は `.fst` を実行します。macOS と Linux では SoX の `play` も必要です。[本体やプラグインの準備](HOST.md)

シーンの `.mdf` に該当する **1 行** を追加します。

**Windows** · [設定例](examples/windows.mdf)

```ini
Plugin_AnyScript_Command=waffle-tts.exe
```

**macOS / Linux** · [設定例](examples/unix.mdf)

```ini
Plugin_AnyScript_Command=./waffle-tts
```

すでに別のスクリプトを登録している場合は、空いている `Plugin_AnyScript_Command1` などを使います。`Plugin_AnyScript_AllLog=false` と `Plugin_Remote_Speak_16k=false` は既定値のままにしてください。後者は Plugin_Audio の再生イベントを受け取るために必要です。待ち受けポートの設定は不要です。

## 3. API キーを設定して音声を選ぶ

シーンのフォルダで端末を開きます。使用する音声と同じワークスペースの [API キー](https://aniwaffle.com/app/keys?utm_source=github&utm_medium=referral&utm_campaign=integration-mmdagent-ex-ja) を用意してください。`ANIWAFFLE_API_KEY` をすでに設定している場合はキー入力を省略できます。

**Windows PowerShell**

```powershell
$env:ANIWAFFLE_API_KEY = [System.Net.NetworkCredential]::new('', (Read-Host 'Aniwaffle API key' -AsSecureString)).Password
.\waffle-tts.exe --list-voices
```

**macOS / Linux**（Bash または Zsh）

```sh
chmod +x ./waffle-tts
export ANIWAFFLE_API_KEY="$(bash -c 'read -rs -p "Aniwaffle API key: " key </dev/tty && printf %s "$key"')"
echo
./waffle-tts --list-voices
```

`--list-voices` は [GET /v1/voices](https://aniwaffle.com/docs/api-voices?utm_source=github&utm_medium=referral&utm_campaign=integration-mmdagent-ex-ja) で取得した一覧を表示します。**左の列をそのままコピー**してください。右の列は表示名です。Studio で ID をコピーした場合は先頭に `waffle:` を付けます。別のワークスペースの ID や表示名だけでは再生できません。指定できない場合に別の音声へ自動で切り替わることはありません。

## 4. いつものシーンで話す

キャラクターが読み込まれた後に実行される `SYNTH_START` の音声名を、選んだものに置き換えます。冒頭の例では `0` がモデルの別名で、`1` が発話キーです。自分のシナリオの設定に合わせてください。[キーごとに音声を切り替える例](examples/voices.fst)

**キーを設定した端末から** MMDAgent-EX を起動します。本体のパスと `main.mdf` は自分の環境に合わせます。

```powershell
& 'C:\Tools\MMDAgent-EX-x64-v2.1\MMDAgent-EX.exe' '.\main.mdf'
```

```sh
"$HOME/MMDAgent-EX-2.1/Release/MMDAgent-EX" ./main.mdf
```

キャラクターのウィンドウを選択し、例の場合は **1** を押してください。選んだ音声で一度だけ読み上げます。対応するコマンドを受け取るたびにオンラインで合成し、料金が発生する場合があります。シナリオから自動発話もできるため、キーを設定した環境では信頼できるシーンとプラグインだけを使用してください。キーは `.mdf` や `.fst`、コマンド引数、Git に残さないでください。

## イベントとトラブルシューティング

| 状況 | 動作・確認点 |
| --- | --- |
| 発話開始・終了 | `SYNTH_EVENT_START\|0` はプレイヤーの開始時、`SYNTH_EVENT_STOP\|0` は音声再生と発話処理の両方が終わったときに届きます。 |
| 発話を中断したい | `SYNTH_STOP\|0` を送ります。サーバーで処理済みの分は取り消せません。同じモデルへの次の発話は前の発話を中断します。 |
| 複数のキャラクター | 本体の発話プレイヤーは 1 つです。別のモデルの発話は終了イベントを待ってから開始してください。 |
| 無反応 | モデルの別名、イベントの発火条件、4 つのプラグイン、実行ファイルの場所を確認します。 |
| 音声を選べない | 同じ API キーで `--list-voices` を実行し、左列の値を使います。 |
| 音が出ない・終了しない | 既定の音声出力、Plugin_Audio、SoX、手順 2 の設定を確認してください。 |
| エラー | `WAFFLE_ERROR\|0\|理由` を処理してください。例は `missing_api_key`、`http_401`、`http_429`、`busy`、`timeout` です。失敗時には発話開始が届かない場合があります。 |

公式の [AnyScript](https://mmdagent-ex.dev/docs/submodule/) が [音声合成メッセージ](https://mmdagent-ex.dev/docs/tts-test/) を受け渡します。`waffle:` で始まる音声名だけを処理し、[Aniwaffle API](https://aniwaffle.com/docs/openai-compatible?utm_source=github&utm_medium=referral&utm_campaign=integration-mmdagent-ex-ja) の `waffle:0.1-preview` に指定の ID を送ります。自動再試行はありません。セリフは 60 秒未満の単位に区切り、音声 ID やモデルの別名には空白、改行、縦棒を使わないでください。

返された WAV はそのまま一時ファイルに保存し、[SPEAK_START](https://mmdagent-ex.dev/docs/sound/) で本体に渡します。再生と口の動きは MMDAgent-EX が担当します。正常終了時に一時ファイルを削除します。調査時は AnyScript のコマンド末尾に ` --trace events.log` を付けます。ファイル名は未使用のものにしてください。本体のログには台詞や一時ファイルのパスが残る場合があります。

`go test ./...` で API キーを使わずにテストできます。[MIT](LICENSE) はこのモジュールに適用されます。MMDAgent-EX と Aniwaffle の利用条件は各提供元をご確認ください。
