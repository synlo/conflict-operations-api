"""Build the reviewed public source archive from an immutable Git tree."""
import argparse
import hashlib
from pathlib import Path
import re
import subprocess
import zipfile


def build(version, dest, revision="HEAD"):
    if not re.fullmatch(r"[0-9]+[.][0-9]+[.][0-9]+", version):
        raise ValueError("Invalid release version")
    tracked = ["LICENSE", "game/everon/README.md", "game/everon/COAPI_OptionalWorkBudget.c",
               "game/everon/COExample_Balance.c", "game/everon/COExample_Checks.c",
               "coapi/framework/frame_compare.py", "examples/frame-blocks.json",
               "tests/test_frame_compare.py", f"releases/{version}.md", "releases/2.5.25.md"]
    if version == "2.5.30":
        tracked.extend(["releases/2.5.29.md", "coapi/framework/frame_diagnostics.py",
                        "tests/test_frame_diagnostics.py"])
    if version in ("2.5.29", "2.5.30"):
        tracked.append("releases/2.5.28.md")
    if version in ("2.5.28", "2.5.29", "2.5.30"):
        tracked.extend(["releases/2.5.27.md", "coapi/api/proofs.py", "coapi/community/links.py",
                        "coapi/framework/connection_windows.py", "tests/test_connection_windows.py"])
    if version in ("2.5.27", "2.5.28", "2.5.29", "2.5.30"):
        tracked.extend(["game/everon/COExample_Duty.c", "game/everon/COExample_FrameWindow.c",
                        "releases/2.5.26.md", "examples/frame_windows.py",
                        "tests/test_frame_windows.py"])
    commit = subprocess.check_output(["git", "rev-parse", "--verify", revision + "^{commit}"]).decode().strip()
    files = {name: subprocess.check_output(["git", "show", commit + ":" + name]) for name in sorted(set(tracked))}
    if not files[f"releases/{version}.md"].startswith(("# Everon " + version + "\n").encode()):
        raise ValueError("Game notes and version disagree")
    files["SHA256SUMS"] = "".join(hashlib.sha256(b).hexdigest() + "  " + n + "\n" for n, b in files.items()).encode()
    out = dest / f"everon-{version}-source.zip"
    with zipfile.ZipFile(out, "x") as z:
        for name, data in files.items():
            entry = zipfile.ZipInfo(name)
            entry.create_system = 3
            entry.external_attr = 0o100644 << 16
            z.writestr(entry, data)
    with zipfile.ZipFile(out) as z:
        if z.testzip() or {n: z.read(n) for n in z.namelist()} != files:
            raise ValueError("Archive verification failed")
    digest = hashlib.sha256(out.read_bytes()).hexdigest()
    with out.with_suffix(".zip.sha256").open("x", encoding="utf-8", newline="\n") as f:
        f.write(digest + "  " + out.name + "\n")
    return digest


if __name__ == "__main__":
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("version")
    args.add_argument("destination", type=Path)
    params = args.parse_args()
    print(build(params.version, params.destination))
