"""Exercise the official Windows host on a CI runner without a GPU."""

import shutil
import sys
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import demo
import host


def check(release, mesa):
    stage = host.stage

    def with_renderer(*args, **kwargs):
        binary, settings = stage(*args, **kwargs)
        # Keep the software OpenGL driver local to the disposable CI process.
        for name in ("opengl32.dll", "libgallium_wgl.dll"):
            shutil.copy2(mesa / name, binary.parent / name)
        return binary, settings

    with patch.object(host, "stage", with_renderer):
        demo.main(["--host", release, "--sample", "--check"])


if __name__ == "__main__":
    check(sys.argv[1], Path(sys.argv[2]))
