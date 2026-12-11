"""Verify archived Stage B trace bytes against the accompanying manuscript manifest."""
import argparse
import hashlib
import json
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--release", required=True, type=Path)
    args = parser.parse_args()
    summary = Path(__file__).with_name("revision_numbers.json")
    manifest = json.loads(summary.read_text(encoding="utf-8"))["manifest"]
    if len(manifest) != 294:
        raise SystemExit("Expected 294 Stage B files in the supplied manifest.")
    failures = []
    for name, expected in sorted(manifest.items()):
        if Path(name).name != name:
            raise SystemExit(f"Invalid manifest filename: {name}")
        trace = args.release / "results" / "rank_inv" / name
        if not trace.is_file():
            failures.append(f"{name}: missing")
        elif hashlib.sha256(trace.read_bytes()).hexdigest() != expected:
            failures.append(f"{name}: SHA-256 mismatch")
    if failures:
        raise SystemExit("\n".join(failures))
    print(f"Verified all {len(manifest)} Stage B files against the public-archive SHA-256 manifest.")


if __name__ == "__main__":
    main()
