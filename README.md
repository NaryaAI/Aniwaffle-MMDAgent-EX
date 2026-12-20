# Aniwaffle × MMDAgent-EX

[English guide](README.en.md) · [サンプル一式をダウンロード](https://github.com/NaryaAI/Aniwaffle-MMDAgent-EX/archive/refs/heads/main.zip) · [API キーを取得](https://aniwaffle.com/app/keys) · [テスト結果](https://github.com/NaryaAI/Aniwaffle-MMDAgent-EX/actions/workflows/test.yml)

日本語のセリフを入力し、MMDAgent-EX 2.1 の画面で確認すると、キャラクターが Waffle Mono の Maki の声で話します。Python から Aniwaffle の音声合成 API を呼び、付属の [Plugin_Remote](https://mmdagent-ex.dev/docs/remote-speech/) に音声を渡します。再生とリップシンクは MMDAgent-EX が担当します。

初回は `--sample` を使うと、[meter.py](meter.py) が小さなロボット Meter の 3D モデルと口のモーフを一時フォルダに作ります。モデルを別途用意する必要はありません。Python 3.10 以降の標準ライブラリだけで動きます。入力ウィンドウを使う場合は Tk も必要です。

**API キーと MMDAgent-EX がある場合** 次の手順で `--online` を使います。MMDAgent-EX で確認したセリフをその場で合成するため、音声ファイルの準備は不要です。[Windows](#windows-x64-で最初の一言を再生する) · [macOS と Linux](#macos-と-linux) · [各環境のテスト結果と手順（英語）](docs/live-test.md)

## Windows x64 で最初の一言を再生する

1. [Python 3](https://www.python.org/downloads/windows/) をインストールします。インストール時にランチャーと Tcl/Tk を含めてください。
2. [MMDAgent-EX 2.1 x64 の公式 ZIP](https://github.com/mmdagent-ex/MMDAgent-EX/releases/download/v2.1/MMDAgent-EX-x64-v2.1.zip) を展開します。`MMDAgent-EX.exe`、`AppData`、`Plugins`、`DLLs64` は同じフォルダに置きます。[Visual C++ v14 x64 ランタイム](https://learn.microsoft.com/ja-jp/cpp/windows/latest-supported-vc-redist) が必要です。
3. [このリポジトリの ZIP](https://github.com/NaryaAI/Aniwaffle-MMDAgent-EX/archive/refs/heads/main.zip) も別の場所に展開します。`demo.py` と同じ場所にある **Start.cmd** をダブルクリックします。
4. 端末に **MMDAgent-EX.exe を含むフォルダ** をドラッグして Enter を押します。MMDAgent-EX は自動で起動します。
5. **Aniwaffle API キー（非表示）** が表示されたら [API キー](https://aniwaffle.com/app/keys) を貼り付けて Enter を押します。入力した文字は表示されません。キーをファイルやコマンドに書く必要はありません。
6. **読み上げるセリフ** に「こんにちは、聞こえますか？」と入力して **MMDAgent-EX に送る** を押します。ロボットのウィンドウに移り、**Waffle で読み上げる** を選ぶと合成し、音声に合わせて口が動きます。**キャンセル** を選ぶと API は呼ばれません。確認したセリフごとに料金が発生する場合があります。
7. 次のセリフを入力するか、入力ウィンドウを閉じて終了します。波形は送信した音声です。

### PowerShell から起動する場合

`demo.py` のフォルダで実行します。下のパスを手元の展開先に変えてください。`py` がない場合は `py -3` を `python` に置き換えます。

```powershell
$Mmd = "C:\Tools\MMDAgent-EX-x64-v2.1"
py -3 -IB demo.py --host "$Mmd" --sample --check
py -3 -IB demo.py --host "$Mmd" --sample --online --gui
```

最初のコマンドはキー不要です。モデルを読み込み、`AVATAR|START` を受け取ると `OK` と表示して終了します。音は出ません。2 番目のコマンドで上の手順 5 に進みます。

端末で入力する場合は、2 番目のコマンドから `--gui` を外します。API キーを入力後、1 回目はセリフを入力してロボットの画面で **キャンセル**、2 回目は別のセリフを入力して **Waffle で読み上げる** を選びます。2 回目だけが再生され、その後に終了します。

## macOS と Linux

`demo.py` のあるフォルダで作業します。[MMDAgent-EX v2.1](https://github.com/mmdagent-ex/MMDAgent-EX/releases/tag/v2.1) のビルドがある場合は「ビルド後の起動」に進みます。デスクトップ環境、OpenGL、既定の音声出力が必要です。

### macOS でのビルド

Xcode Command Line Tools、[Homebrew](https://brew.sh/)、Git と Python 3.10 以降を用意します。[ビルドスクリプト](scripts/build-macos.sh) は新しいフォルダだけを使い、v2.1 の Cocoa の変数宣言、Poco 用の C++17、libpng の zlib リンクを調整します。すでに存在するフォルダは変更しません。

```sh
brew install cmake poco glew libjpeg re2 portaudio minizip libsndfile libsamplerate sox rabbitmq-c libomp librdkafka jpeg-turbo
sh scripts/build-macos.sh "$HOME/MMDAgent-EX-2.1"
```

入力ウィンドウを使う場合は `python3 -m tkinter` でテスト画面を開き、確認後に閉じてください。Homebrew の Python で Tk が見つからない場合は、Python と同じバージョンの Tk を追加します。例として Python 3.14 なら [`brew install python-tk@3.14`](https://formulae.brew.sh/formula/python-tk@3.14) です。端末からの入力なら Tk は不要です。

### Ubuntu でのビルド

Git と Python 3.10 以降が必要です。[公式手順](https://mmdagent-ex.dev/docs/build/) の依存パッケージを確認してインストールし、本体と Plugin_Remote をビルドします。GUI には `python3-tk` も必要です。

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

### ビルド後の起動

`Release` 内の実行ファイル `MMDAgent-EX`、`Plugins/Plugin_Remote.so`、`AppData` を一緒に残します。別の場所にビルドした場合はパスを変更してください。

```sh
MMD="$HOME/MMDAgent-EX-2.1/Release"
python3 -IB demo.py --host "$MMD" --sample --check
python3 -IB demo.py --host "$MMD" --sample --online --gui
```

最初のコマンドで接続を確認します。2 番目のコマンドでは端末に API キーを貼り付けて Enter を押し、入力画面に短いセリフを入力します。**MMDAgent-EX に送る** を押し、ロボットの画面で **Waffle で読み上げる** を選んでください。macOS では `sh Start.command` から起動して `Release` を指定する方法もあります。Tk がない場合は `--gui` を外してください。

## 起動オプション

| やりたいこと | 指定方法 |
| --- | --- |
| キーを使わず手元の WAV で音と口の動きを試す | `--online --gui` を `--wav "voice.wav"` に変更。16 bit 整数 PCM、モノラルまたはステレオ、8〜192 kHz、64 MiB 以下 |
| Tk を使わずに入力する | `--online` だけにすると端末で 2 回入力。空欄で Enter を押すと例文を使用 |
| 自分のモデルを使う | `--sample` を `--character "path/to/hero.pmd"` に変更。利用許諾のある PMD を指定 |
| 自分のシーンで試す | [既存シーンの接続方法](#既存シーンの接続方法) |

自分のモデルでは、テクスチャを元の場所に残し、隣に UTF-8 の `hero.pmd.shapemap` を用意します。右側の名前は実際のモーフ名に合わせてください。

```text
LIP_A あ
LIP_I い
LIP_U う
LIP_O お
```

## 既存シーンの接続方法

1. [remote.mdf](examples/remote.mdf) の設定をシーンの `.mdf` のコピーに取り込みます。既存の WebSocket 接続や同時に確認画面を出す処理は停止します。
2. **先に** `python3 -IB demo.py --existing --alias 0 --online --gui` を実行します。Windows では `python3` を `py -3` に変えます。`0` はシーン内のキャラクターの別名に合わせます。
3. 120 秒以内にそのシーンで MMDAgent-EX を起動します。キャラクターが見えたら端末で Enter を押し、キーを入力します。接続先は `127.0.0.1:39393` です。変更時は `--port` と MDF の両方を同じ値にしてください。終了後も自分で起動した本体は残ります。

## うまく動かない場合

- **起動直後に終了** 実行ファイルだけを移動せず、まず公式の配布物やビルドが単体で起動することを確認します。自動起動は一時フォルダに本体と必要なファイルをコピーします。実行が制限される環境では既存シーンを使ってください。
- **確認画面が見えない** 入力ウィンドウの後ろにある MMDAgent-EX を確認してください。1 行 1〜80 文字で、縦棒と改行は使えません。
- **音が出ない** Windows のリモートデスクトップでは接続時に音声のリダイレクトを有効にします。既定の出力デバイスを設定して再起動し、まず短い音声の WAV で試します。口だけ動かない場合はモデルのモーフ名と `AppData/Julius` を確認します。
- **HTTP エラー** キー、利用権限、残高、回線を確認してください。キーを含む画面やログは公開しないでください。

## 開発とデータの扱い

[実装ガイド](README.en.md#integration-details) · [入力と確認](demo.py) · [音声変換と送信](waffle.py) · [起動処理](host.py)

`--online` のときだけキーを使います。非表示入力の代わりに非公開の環境変数 `ANIWAFFLE_API_KEY` も使えます。セリフは確認前にローカルの本体へ届き、ログに残ることがあります。認証のないローカル TCP を使うため、信頼できる専用環境で実行してください。確認すると `https://aniwaffle.com/v1/audio/speech` へ 1 回だけ送ります。モデルは `waffle:0.1-preview`、声は `builtin_voice_051`。自動再試行はありません。口の動きは音声からの推定で、最後の再生完了を返すイベントはありません。

`python3 -B -m unittest discover -s tests` でキー不要のテストを実行できます。CI は Python 側の動作と Windows 配布物の構成を検査します。実際の確認画面はデスクトップで `python3 -IB tests/check_desktop.py --host "$MMD"` を使うと、キーなしでキャンセルと決定をテストできます。音声は送信しません。実際の音声合成から再生、口の動きまで確認するときは [オンラインでのテスト手順](docs/live-test.md) に沿って新しいセリフを入力してください。Windows の端末と Linux の入力ウィンドウでオンライン再生と発話後の閉口を確認しました。文中の無音区間でも口が少し動くことがあります。

このコードと Meter は [MIT](LICENSE) です。MMDAgent-EX、依存ライブラリ、外部モデル、Aniwaffle サービスは各提供元の利用条件に従ってください。
