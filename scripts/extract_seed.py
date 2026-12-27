#!/usr/bin/env python3
"""Extract and validate UniXNU's packed macOS Data seed from a vendor_boot image.

The script reuses the port's own vendor_boot parser and the upstream
DarwinBoot packed_ramdisk validator. It is intentionally dependency-light and
is meant to run on the macOS GitHub Actions runner.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path


def run_checked(command: list[str], *, cwd: Path | None = None) -> None:
    print("+", " ".join(command), flush=True)
    env = os.environ.copy()
    # mtools otherwise tries to inspect the host's floppy drives/config on macOS.
    env["MTOOLS_SKIP_CHECK"] = "1"
    try:
        subprocess.run(command, cwd=cwd, env=env, check=True)
    except FileNotFoundError as exc:
        raise SystemExit(f"Required tool was not found: {command[0]}") from exc
    except subprocess.CalledProcessError as exc:
        raise SystemExit(f"Command failed with exit code {exc.returncode}: {command[0]}") from exc


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--vendor-boot",
        required=True,
        type=Path,
        help="vendor_boot image whose payload contains EFI/UniXNU/Payloads/scratch-data.img",
    )
    parser.add_argument(
        "--port-dir",
        required=True,
        type=Path,
        help="checkout of yunbim/UniXNU-uke-macos (provides tools/unixnu)",
    )
    parser.add_argument(
        "--upstream-dir",
        required=True,
        type=Path,
        help="checkout of UniXNU/UniXNU with the DarwinBoot submodule initialized",
    )
    parser.add_argument(
        "--tiano",
        required=True,
        type=Path,
        help="path to the built EDK II TianoCompress executable",
    )
    parser.add_argument(
        "--output",
        required=True,
        type=Path,
        help="destination for the extracted packed .dbr seed",
    )
    parser.add_argument(
        "--expect-gib",
        type=int,
        help="optional expected logical seed size in GiB",
    )
    args = parser.parse_args()

    vendor_boot_path = args.vendor_boot.resolve()
    port_dir = args.port_dir.resolve()
    upstream_dir = args.upstream_dir.resolve()
    output = args.output.resolve()
    tiano = args.tiano.resolve()

    if output.exists():
        raise SystemExit(f"Refusing to overwrite an existing file: {output}")
    if not vendor_boot_path.is_file():
        raise SystemExit(f"vendor_boot image not found: {vendor_boot_path}")
    if not tiano.is_file():
        raise SystemExit(f"TianoCompress not found: {tiano}")
    if not os.access(tiano, os.X_OK):
        raise SystemExit(f"TianoCompress is not executable: {tiano}")

    port_tools = port_dir / "tools"
    darwin_test = upstream_dir / "drivers" / "DarwinBoot" / "Test"
    if not (port_tools / "unixnu" / "vendor_boot.py").is_file():
        raise SystemExit(f"Missing port vendor_boot module under {port_tools}")
    if not (darwin_test / "packed_ramdisk.py").is_file():
        raise SystemExit(f"Missing upstream packed_ramdisk.py under {darwin_test}")

    sys.path.insert(0, str(port_tools))
    from unixnu import vendor_boot  # type: ignore[import-not-found]

    image = vendor_boot.parse(vendor_boot_path.read_bytes())
    if not isinstance(image, dict) or not isinstance(image.get("ramdisk"), bytes):
        raise SystemExit("vendor_boot parser did not return a ramdisk byte string")
    ramdisk = image["ramdisk"]
    print(f"vendor_boot ramdisk: {len(ramdisk)} bytes")

    output.parent.mkdir(parents=True, exist_ok=True)
    try:
        with tempfile.TemporaryDirectory(prefix="uke-extract-") as tmp:
            tmpdir = Path(tmp)
            payload = tmpdir / "payload.efi"
            fat = tmpdir / "payload.fat"
            payload.write_bytes(ramdisk)
            run_checked([str(tiano), "-d", "--uefi", "-q", "-o", str(fat), str(payload)])
            run_checked(
                [
                    "mcopy",
                    "-o",
                    "-i",
                    str(fat),
                    "::/EFI/UniXNU/Payloads/scratch-data.img",
                    str(output),
                ]
            )

        sys.path.insert(0, str(darwin_test))
        import packed_ramdisk  # type: ignore[import-not-found]

        blob = output.read_bytes()
        logical, extents = packed_ramdisk.regions(blob)
        metadata, _header = packed_ramdisk.inspect(output)

        if args.expect_gib is not None:
            expected = args.expect_gib * 1024 ** 3
            if logical != expected:
                raise SystemExit(
                    f"Logical seed size mismatch: got {logical} bytes "
                    f"({logical / 1024 ** 3:.6f} GiB), expected {expected} bytes "
                    f"({args.expect_gib} GiB)"
                )

        report = {
            "source_vendor_boot": str(vendor_boot_path),
            "output": str(output),
            "logical_bytes": logical,
            "logical_gib": logical / 1024 ** 3,
            "encoded_bytes": len(blob),
            "encoded_sha256": hashlib.sha256(blob).hexdigest(),
            "extent_count": len(extents),
            "packed_ramdisk_metadata": metadata,
        }
        print(json.dumps(report, indent=2))
    except BaseException:
        # Do not leave a truncated or non-packable seed behind for the next step.
        try:
            output.unlink()
        except FileNotFoundError:
            pass
        raise

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
