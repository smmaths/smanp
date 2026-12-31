"""Bounded, in-memory ZIP and metadata reads for decisions and source artifacts."""

from __future__ import annotations

import io
import json
import math
import stat
import struct
import unicodedata
import zipfile
import zlib
from dataclasses import dataclass
from pathlib import Path

MIB = 1024 * 1024
MAX_ARCHIVE = 128 * MIB
MAX_METADATA = 8 * MIB
MAX_DIRECTORY = 8 * MIB


class InspectionError(ValueError):
    """Invalid archive or metadata. Absence of an external dependency is separate."""


@dataclass
class Budget:
    """One cumulative budget for the decision and all its nested archives."""

    remaining_bytes: int = 256 * MIB
    remaining_entries: int = 4096


def _path(info: zipfile.ZipInfo) -> str:
    name = info.orig_filename
    parts = name.removesuffix("/").split("/")
    if (
        name != info.filename
        or len(name) > 1024
        or len(parts) > 64
        or any(c in name for c in "\\\x00:")
        or any(ord(c) < 32 for c in name)
        or any(not p or p.endswith((" ", ".")) for p in parts)
    ):
        raise InspectionError(f"Unsafe archive path: {name!r}")
    kind = stat.S_IFMT(info.external_attr >> 16)
    if kind not in (0, stat.S_IFDIR if info.is_dir() else stat.S_IFREG):
        raise InspectionError(f"Unsupported archive member: {name}")
    return name.removesuffix("/")


def _check_directory(source: bytes, budget: Budget) -> None:
    """Bound ZIP metadata before ZipFile allocates one ZipInfo per member.

    Decision archives are single-disk ZIPs. The size limits are below ZIP64
    thresholds. Count actual central records too, since totals are untrusted.
    """
    end = source.rfind(b"PK\x05\x06", max(0, len(source) - 65557))
    if end < 0 or end + 22 > len(source):
        raise InspectionError("Unreadable ZIP directory")
    disk, start_disk, count, total, size, offset, comment = struct.unpack_from(
        "<4H2IH", source, end + 4
    )
    if (
        disk
        or start_disk
        or count != total
        or offset + size != end
        or end + 22 + comment != len(source)
        or size > MAX_DIRECTORY
    ):
        raise InspectionError("Invalid or oversized ZIP directory")
    if total > budget.remaining_entries:
        raise InspectionError("Too many archive members")
    for _ in range(total):
        if offset + 46 > end or source[offset : offset + 4] != b"PK\x01\x02":
            raise InspectionError("Invalid ZIP directory entry")
        lengths = struct.unpack_from("<3H", source, offset + 28)
        offset += 46 + sum(lengths)
    if offset != end:
        raise InspectionError("ZIP directory count mismatch")
    budget.remaining_entries -= total


def read_archive(source: Path | bytes, budget: Budget) -> dict[str, bytes]:
    """Snapshot the bytes once. No extraction or second read by pathname."""
    if isinstance(source, Path):
        with source.open("rb") as stream:
            source = stream.read(MAX_ARCHIVE + 1)
    if len(source) > MAX_ARCHIVE:
        raise InspectionError("Archive exceeds size limit")
    _check_directory(source, budget)
    files = {}
    seen = set()
    directories = set()
    file_keys = set()
    try:
        with zipfile.ZipFile(io.BytesIO(source)) as archive:
            for info in archive.infolist():
                name = _path(info)
                key = unicodedata.normalize("NFC", name).casefold()
                parts = key.split("/")
                parents = {"/".join(parts[:i]) for i in range(1, len(parts))}
                if (
                    key in seen
                    or (key in directories and not info.is_dir())
                    or parents & file_keys
                ):
                    raise InspectionError(f"Ambiguous archive path: {name}")
                seen.add(key)
                directories.update(parents)
                if info.is_dir():
                    directories.add(key)
                    if info.file_size:
                        raise InspectionError("Nonempty directory entry")
                    continue
                file_keys.add(key)
                if info.flag_bits & 1 or info.compress_type not in (
                    zipfile.ZIP_STORED,
                    zipfile.ZIP_DEFLATED,
                ):
                    raise InspectionError(f"Unsupported encoding: {name}")
                if (
                    info.compress_size > len(source)
                    or info.file_size > budget.remaining_bytes
                ):
                    raise InspectionError("Expanded archive exceeds size limit")
                if (
                    name in ("model.json", "manifest.json")
                    and info.file_size > MAX_METADATA
                ):
                    raise InspectionError(f"Oversized metadata: {name}")
                with archive.open(info) as member:
                    data = member.read(info.file_size + 1)
                if len(data) != info.file_size:
                    raise InspectionError(f"Invalid size: {name}")
                budget.remaining_bytes -= len(data)
                files[name] = data
    except (
        zipfile.BadZipFile,
        EOFError,
        UnicodeError,
        NotImplementedError,
        zlib.error,
    ) as exc:
        raise InspectionError(f"Unreadable ZIP: {exc}") from exc
    return files


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise InspectionError(f"Duplicate JSON key: {key}")
        result[key] = value
    return result


def _number(text):
    value = float(text)
    if not math.isfinite(value):
        raise InspectionError("Non-finite JSON number")
    return value


def metadata(files: dict[str, bytes], name: str) -> dict:
    if name not in files:
        raise InspectionError(f"Package missing {name}")
    try:
        value = json.loads(
            files[name].decode("utf-8"),
            object_pairs_hook=_unique_object,
            parse_constant=_number,
            parse_float=_number,
        )
    except (ValueError, RecursionError) as exc:
        raise InspectionError(f"Invalid {name}: {exc}") from exc
    if not isinstance(value, dict):
        raise InspectionError(f"Expected object in {name}")
    return value
