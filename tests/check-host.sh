#!/bin/sh
# Test the real FST -> AnyScript path without sending anything to Aniwaffle.
set -eu
unset ANIWAFFLE_API_KEY
host="$(cd "$1" && pwd)/MMDAgent-EX"
work=$(mktemp -d)
pid=""
cleanup() {
  if [ -n "$pid" ]; then
    kill "$pid" 2>/dev/null || true
    wait "$pid" 2>/dev/null || true
  fi
  if [ -d "$work" ]; then
    find "$work" -depth -delete
  fi
}
trap cleanup EXIT
go build -o "$work/waffle-tts" .
cd "$work"
export MMDAgentContentDir="$work/history"
cat > main.mdf <<'MDF'
http_server=false
use_stdinout=false
disablePlugin=ALL
enablePlugin=AnyScript,Remote,Audio,VIManager
Plugin_AnyScript_Command=./waffle-tts --trace events.log
Plugin_AnyScript_AllLog=false
Plugin_Remote_EnableClient=false
Plugin_Remote_EnableServer=false
Plugin_Remote_Speak_16k=false
MDF
cat > main.fst <<'FST'
0 READY:
    <eps> SYNTH_START|0|waffle:example|こんにちは。
FST
"$host" main.mdf >host.log 2>&1 &
pid=$!
for i in $(seq 1 150); do
  if grep -q 'WAFFLE_ERROR missing_api_key' events.log 2>/dev/null; then
    echo 'The host launched waffle-tts and dispatched SYNTH_START.'
    exit 0
  fi
  kill -0 "$pid" 2>/dev/null || break
  sleep 0.2
done
tail -40 host.log
exit 1
