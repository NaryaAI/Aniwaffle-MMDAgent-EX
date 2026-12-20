#!/bin/sh
set -eu
here=$(CDPATH= cd -P "$(dirname "$0")" && pwd)
if [ "$#" -eq 0 ]; then set -- --sample; fi
for py in python3 /opt/homebrew/bin/python3 /usr/local/bin/python3; do
    if command -v "$py" >/dev/null 2>&1 && "$py" -IB -c 'import sys, tkinter; sys.exit(sys.version_info < (3, 10))' 2>/dev/null; then
        exec "$py" -IB "$here/demo.py" --online --gui "$@"
    fi
done
echo "Python 3.10 以降と Tk が必要です。端末で使う場合は README.md を参照してください。" >&2
exit 1
