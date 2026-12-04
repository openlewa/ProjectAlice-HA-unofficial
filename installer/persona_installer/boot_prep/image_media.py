"""
Read and write the FAT32 boot partition of a Raspberry Pi OS disk image.

Two writers:

* ``losetup -P`` then mount partition 1. Needs root. Used when ``euid == 0``.
* ``mtools`` (``mcopy``) at the byte offset reported by ``sfdisk``. Works
  without root. Used otherwise.

``.img.xz`` is decompressed with the stdlib ``lzma`` module before either
writer runs. The ``.img`` is written next to the ``.xz`` (suffix stripped).

Sources:
  sfdisk partition dump: util-linux ``sfdisk -d``
  mtools offset syntax: ``mcopy -i image.img@@BYTEOFFSET``
    https://www.gnu.org/software/mtools/manual/mtools.html
"""
from __future__ import annotations

import lzma
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path


def materialize_image(image_path: Path) -> Path:
    """Return a plain ``.img`` path, decompressing ``.img.xz`` if needed."""
    image_path = Path(image_path)
    if not image_path.is_file():
        raise FileNotFoundError(f"Image not found: {image_path}")
    name = image_path.name
    if name.endswith(".img.xz"):
        out = image_path.with_name(name[: -len(".xz")])
        _decompress_xz(image_path, out)
        return out
    if name.endswith(".xz"):
        out = image_path.with_suffix("")
        _decompress_xz(image_path, out)
        return out
    return image_path


def _decompress_xz(src: Path, dest: Path) -> None:
    """Decompress *src* to *dest* when dest is missing or older than src."""
    if dest.exists() and dest.stat().st_mtime >= src.stat().st_mtime:
        return
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".partial")
    try:
        with lzma.open(src, "rb") as inp, open(tmp, "wb") as out:
            shutil.copyfileobj(inp, out)
        os.replace(tmp, dest)
    finally:
        if tmp.exists():
            tmp.unlink()


def parse_sfdisk_offset(text: str, *, which: int = 0) -> int:
    """Return the byte offset of partition *which* (0 = first) from ``sfdisk -d``.

    ``sfdisk -d`` prints ``sector-size: 512`` and ``start=<sectors>`` per
    partition. Offset is ``start * sector-size``.
    """
    sector = 512
    size_match = re.search(r"sector-size:\s*(\d+)", text)
    if size_match:
        sector = int(size_match.group(1))
    starts = [int(n) for n in re.findall(r"start=\s*(\d+)", text)]
    if not starts:
        raise ValueError("sfdisk output has no partition start offsets.")
    if which >= len(starts):
        raise ValueError(
            f"Partition index {which} not in sfdisk output ({len(starts)} partitions)."
        )
    return starts[which] * sector


def parse_mdir_names(text: str) -> list[str]:
    """Extract boot-partition filenames from ``mdir`` output.

    Accepts both ``mdir -b`` (``::/user-data``) and the classic listing.
    """
    names: list[str] = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("Volume ") or line.startswith("Directory "):
            continue
        if line.startswith("::"):
            name = line.split("/")[-1].strip()
            if name:
                names.append(name)
            continue
        # Classic mdir: "user-data        123 2025-11-24  12:00 user-data"
        # or 8.3 "USER-DAT     " — keep the last token when it looks like a name.
        if re.match(r"^[.\w-]+$", line.split()[0]) and not line.lower().startswith(
            ("total ", "bytes ", "free ")
        ):
            token = line.split()[0]
            if token.lower() not in {"directory", "volume"}:
                names.append(token)
    return names


def mcopy_command(image: Path, offset: int, local_file: Path, dest_name: str) -> list[str]:
    """Build an ``mcopy`` argv that writes *local_file* as ``::dest_name``."""
    return [
        "mcopy",
        "-o",
        "-i",
        f"{image}@@{offset}",
        str(local_file),
        f"::{dest_name}",
    ]


def fat_partition_offset(image: Path, *, runner=None) -> int:
    """Run ``sfdisk -d`` and return the boot partition byte offset."""
    run = runner or subprocess.run
    result = run(
        ["sfdisk", "-d", str(image)],
        capture_output=True,
        text=True,
        check=True,
    )
    stdout = result.stdout if hasattr(result, "stdout") else ""
    return parse_sfdisk_offset(stdout)


def list_fat_names(image: Path, offset: int, *, runner=None) -> list[str]:
    """List filenames on the FAT boot partition via ``mdir`` (rootless)."""
    run = runner or subprocess.run
    result = run(
        ["mdir", "-i", f"{image}@@{offset}", "-b"],
        capture_output=True,
        text=True,
        check=False,
    )
    stdout = getattr(result, "stdout", "") or ""
    stderr = getattr(result, "stderr", "") or ""
    return parse_mdir_names(stdout + "\n" + stderr)


def read_fat_file(image: Path, offset: int, name: str, *, runner=None) -> str:
    """Read one file from the FAT partition via ``mtype``."""
    run = runner or subprocess.run
    result = run(
        ["mtype", "-i", f"{image}@@{offset}", f"::{name}"],
        capture_output=True,
        text=True,
        check=False,
    )
    return getattr(result, "stdout", "") or ""


def write_files_mtools(
    image: Path,
    files: dict[str, str],
    *,
    offset: int | None = None,
    runner=None,
) -> list[str]:
    """Write *files* (name → text) into the FAT boot partition with mcopy."""
    run = runner or subprocess.run
    if offset is None:
        offset = fat_partition_offset(image, runner=run)
    written: list[str] = []
    for name, content in files.items():
        tmp = tempfile.NamedTemporaryFile("w", delete=False, encoding="utf-8")
        try:
            tmp.write(content)
            tmp.close()
            cmd = mcopy_command(image, offset, Path(tmp.name), name)
            run(cmd, check=True)
            written.append(f"{image}::{name}")
        except FileNotFoundError as exc:
            raise RuntimeError(
                "mtools is required for rootless image writing (mcopy). "
                "Install the mtools package, or re-run as root to use losetup -P."
            ) from exc
        finally:
            try:
                os.unlink(tmp.name)
            except OSError:
                pass
    return written


def write_files_losetup(image: Path, files: dict[str, str], *, runner=None) -> list[str]:
    """Mount partition 1 with ``losetup -P`` and write *files*. Requires root."""
    if os.geteuid() != 0:
        raise PermissionError("losetup -P requires root (euid 0).")
    run = runner or subprocess.run
    proc = run(
        ["losetup", "--find", "--show", "-P", str(image)],
        capture_output=True,
        text=True,
        check=True,
    )
    loop = (proc.stdout or "").strip().splitlines()[-1].strip()
    if not loop.startswith("/dev/"):
        raise RuntimeError(f"losetup did not return a device node: {loop!r}")
    part = f"{loop}p1"
    mountpoint = tempfile.mkdtemp(prefix="persona-rpi-boot-")
    written: list[str] = []
    try:
        run(["mount", "-o", "rw", part, mountpoint], check=True)
        for name, content in files.items():
            dest = Path(mountpoint) / name
            dest.write_text(content, encoding="utf-8")
            if name.endswith(".sh"):
                dest.chmod(0o755)
            written.append(str(dest))
    finally:
        run(["umount", mountpoint], check=False)
        run(["losetup", "-d", loop], check=False)
        try:
            os.rmdir(mountpoint)
        except OSError:
            pass
    return written
