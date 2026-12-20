"""Check a real MMDAgent-EX installation without running its binaries."""

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import host
import meter


def main(folder):
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp).resolve()
        executable, model = host.check_inputs(folder, meter.build(root))
        staged, config = host.stage(root, executable, model, 39393, sample=True)
        host.check_inputs(staged, model)
        if not config.is_file() or not staged.samefile(root / "Release" / executable.name):
            raise RuntimeError("Missing launch files")
        print(f"Staged {staged.name}, Plugin_Remote, AppData and Meter.")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
