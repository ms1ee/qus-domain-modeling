"""Check the seed-42 archive and optionally restore it to a new output directory."""

import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import zipfile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path,
                        help="New directory for L3 input. Omit to check the archive only.")
    args = parser.parse_args()
    base = Path(__file__).resolve().parents[1]
    config = json.loads((base / "experiment_config.json").read_text(encoding="utf-8"))
    meta = config["l3_initials"]
    archive = base / meta["archive"]
    if hashlib.sha256(archive.read_bytes()).hexdigest() != meta["sha256"]:
        parser.error("Archive checksum mismatch. Check out the matching archive and config.")

    with zipfile.ZipFile(archive) as bundle:
        names = bundle.namelist()
        if len(names) != meta["members"] or len(set(names)) != len(names):
            parser.error("Unexpected file count or duplicate names.")
        if sum(name.endswith("/run.json") for name in names) != meta["trials"]:
            parser.error("Unexpected trial count.")
        for name in names:
            path = PurePosixPath(name)
            if path.is_absolute() or ".." in path.parts or "\\" in name or ":" in name:
                parser.error("Invalid archive path.")
        if bundle.testzip() is not None:
            parser.error("Archive failed CRC verification.")
        print(f"Verified {meta['trials']} L2 trials in {len(names)} files.")
        if args.output is None:
            return
        try:
            args.output.mkdir(exist_ok=False)
        except FileExistsError:
            parser.error("Output already exists. Choose a clean worktree for L3.")
        bundle.extractall(args.output)
        print(f"Restored to {args.output.resolve()}")


if __name__ == "__main__":
    main()
