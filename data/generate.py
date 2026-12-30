"""Generate synthetic patients with Synthea, in batches.

Batches make a long run safe to interrupt: a finished batch is never regenerated, and free disk
space is checked before each one. Usage: python data/generate.py [--patients N] [--batch-size N]
"""

import argparse
import hashlib
import os
import shutil
import subprocess
import time
import urllib.request
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent
CONFIG = DATA_DIR / "synthea.properties"
JAR = DATA_DIR / "synthea" / "synthea-3.3.0.jar"
JAR_URL = (
    "https://github.com/synthetichealth/synthea/releases/download/v3.3.0/"
    "synthea-with-dependencies.jar"
)
JAR_SHA256 = "8ba04f7d73abadd5a377e41edf24c5c83935a1cb07c6d982cd5db731ef1cf445"
CSV_FILES = ("patients.csv", "encounters.csv", "conditions.csv", "medications.csv")

BASE_SEED = 20261228
END_DATE = "20251231"  # last full calendar year
MIN_FREE_GB = 15


def batch_sizes(patients: int, batch_size: int) -> list[int]:
    """Split the total into batches; the last one takes the remainder."""
    if patients < 1 or batch_size < 1:
        raise ValueError("patients and batch_size must be positive")
    full, rest = divmod(patients, batch_size)
    return [batch_size] * full + ([rest] if rest else [])


def is_complete(batch_dir: Path) -> bool:
    """Synthea can exit with code 0 after an error, so check the files, not the exit code."""
    files = [batch_dir / "csv" / name for name in CSV_FILES]
    return all(f.is_file() and f.stat().st_size > 0 for f in files)


def check_free_space(path: Path, min_free_gb: float = MIN_FREE_GB) -> float:
    free_gb = shutil.disk_usage(path).free / 1e9
    if free_gb < min_free_gb:
        raise RuntimeError(f"Only {free_gb:.1f} GB free; stopping below {min_free_gb} GB")
    return free_gb


def ensure_jar() -> None:
    if not JAR.exists():
        JAR.parent.mkdir(parents=True, exist_ok=True)
        partial = JAR.with_suffix(".part")
        urllib.request.urlretrieve(JAR_URL, partial)
        partial.replace(JAR)
    with JAR.open("rb") as f:
        digest = hashlib.file_digest(f, "sha256").hexdigest()
    if digest != JAR_SHA256:
        raise RuntimeError(f"Unexpected checksum for {JAR}: {digest}")


def find_java() -> str:
    home = os.environ.get("JAVA_HOME")
    java = shutil.which("java", path=str(Path(home) / "bin")) if home else shutil.which("java")
    if not java:
        raise RuntimeError("Java not found. Install a JDK (17 is tested) or set JAVA_HOME.")
    return java


def run_batch(java: str, out_dir: Path, patients: int, seed: int, threads: int) -> None:
    """Write to a .partial folder and rename at the end, so a killed run never looks finished."""
    partial = out_dir.with_name(out_dir.name + ".partial")
    shutil.rmtree(partial, ignore_errors=True)
    partial.mkdir(parents=True)
    command = [java, "-Xmx6g", "-jar", str(JAR), "-c", str(CONFIG)]
    command += ["-p", str(patients), "-s", str(seed), "-cs", str(seed)]
    command += ["-r", END_DATE, "-e", END_DATE]
    command += [f"--generate.thread_pool_size={threads}", f"--exporter.baseDirectory={partial}"]
    log = partial / "synthea.log"
    with log.open("w") as f:
        subprocess.run(command, stdout=f, stderr=subprocess.STDOUT, check=True)
    if not is_complete(partial):
        raise RuntimeError(f"Synthea wrote incomplete output; see {log}")
    partial.rename(out_dir)


def generate(out_dir: Path, patients: int, batch_size: int, threads: int) -> None:
    ensure_jar()
    java = find_java()
    out_dir.mkdir(parents=True, exist_ok=True)
    sizes = batch_sizes(patients, batch_size)
    for i, size in enumerate(sizes):
        # The size is in the name so a rerun with other settings cannot reuse the wrong batch.
        batch_dir = out_dir / f"batch_{i:03d}_n{size}"
        if is_complete(batch_dir):
            print(f"{batch_dir.name}: already done", flush=True)
            continue
        free_gb = check_free_space(out_dir)
        start = time.monotonic()
        run_batch(java, batch_dir, size, BASE_SEED + i, threads)
        seconds = time.monotonic() - start
        print(
            f"{batch_dir.name} of {len(sizes)}: {seconds:.0f}s, {free_gb:.1f} GB free", flush=True
        )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--patients", type=int, default=50_000, help="living patients to generate")
    parser.add_argument("--batch-size", type=int, default=5_000)
    # Leave two cores free so the computer stays usable.
    parser.add_argument("--threads", type=int, default=max(1, (os.cpu_count() or 4) - 2))
    parser.add_argument("--out", type=Path, default=DATA_DIR / "raw" / "synthea")
    args = parser.parse_args()
    generate(args.out, args.patients, args.batch_size, args.threads)


if __name__ == "__main__":
    main()
