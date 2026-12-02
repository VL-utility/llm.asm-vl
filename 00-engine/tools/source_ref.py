#!/usr/bin/env python3
"""Create a Structural-Vision SourceRef v1 for one exact local file.

This is an explicit preflight/evidence tool. It is not invoked by inference
startup and does not authenticate the file's origin or validate its format.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import re
import stat
import struct
import sys
from typing import Any, Mapping

SOURCE_REF_SCHEMA = "structural-vision.source-ref.v1"
OUTPUT_SCHEMA = "llm-asm.source-evidence.v1"
HASH_CHUNK_BYTES = 1024 * 1024
SCOPE_VALUES = {
    "complete-inline-bytes",
    "complete-object",
    "verified-range",
    "observed-range",
    "partial-capture",
    "synthetic-fixture",
}
DIGEST_RE = re.compile(r"[0-9a-f]{64}\Z")


class SourceRefError(ValueError):
    """The source cannot be read consistently or its identity is malformed."""


def _validate_json(value: Any, path: str = "$") -> None:
    """Match Structural-Vision's accepted immutable JSON value algebra."""
    if value is None or type(value) in (str, bool, int):
        return
    if type(value) is float:
        if not math.isfinite(value):
            raise SourceRefError(f"{path} contains a non-finite number")
        return
    if isinstance(value, Mapping):
        for key, item in value.items():
            if type(key) is not str or not key:
                raise SourceRefError(f"{path} mapping keys must be non-empty strings")
            _validate_json(item, f"{path}.{key}")
        return
    if isinstance(value, (list, tuple)):
        for index, item in enumerate(value):
            _validate_json(item, f"{path}[{index}]")
        return
    raise SourceRefError(f"{path} contains unsupported value type {type(value).__name__}")


def canonical_json_bytes(value: Any) -> bytes:
    """Match Structural-Vision canonical JSON: sorted, compact UTF-8, finite JSON."""
    _validate_json(value)
    try:
        return json.dumps(
            value,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
            allow_nan=False,
        ).encode("utf-8")
    except (TypeError, ValueError, UnicodeError) as exc:
        raise SourceRefError(f"value is not canonical JSON: {exc}") from exc


def source_ref_digest(source_ref: Mapping[str, Any]) -> str:
    """Match SourceRef.digest = SHA256(schema || NUL || canonical_json(to_dict()))."""
    if not isinstance(source_ref, Mapping) or source_ref.get("schema") != SOURCE_REF_SCHEMA:
        raise SourceRefError(f"source ref schema must be {SOURCE_REF_SCHEMA}")
    payload = canonical_json_bytes(dict(source_ref))
    return hashlib.sha256(SOURCE_REF_SCHEMA.encode("utf-8") + b"\x00" + payload).hexdigest()


def build_source_ref(
    *,
    content_digest: str,
    source_id: str,
    revision: str,
    scope: str,
    locator: Mapping[str, Any],
    provenance: Mapping[str, Any],
) -> dict[str, Any]:
    """Build the exact SourceRef v1 wire record and its domain-separated identity."""
    if not isinstance(content_digest, str) or DIGEST_RE.fullmatch(content_digest) is None:
        raise SourceRefError("content_digest must be lowercase SHA-256 hexadecimal")
    if not isinstance(source_id, str) or not source_id.strip():
        raise SourceRefError("source_id must be a non-empty string")
    if not isinstance(revision, str) or not revision.strip():
        raise SourceRefError("revision must be a non-empty string")
    if not isinstance(scope, str) or scope not in SCOPE_VALUES:
        raise SourceRefError(f"scope must be one of: {', '.join(sorted(SCOPE_VALUES))}")
    if not isinstance(locator, Mapping) or not isinstance(provenance, Mapping):
        raise SourceRefError("locator and provenance must be mappings")

    detached_locator = dict(locator)
    detached_provenance = dict(provenance)
    start = detached_locator.get("byte_start")
    end = detached_locator.get("byte_end")
    for name, value in (("byte_start", start), ("byte_end", end)):
        if value is not None and (type(value) is not int or value < 0):
            raise SourceRefError(f"locator.{name} must be a non-negative integer")
    if start is not None and end is not None and end < start:
        raise SourceRefError("locator.byte_end must be greater than or equal to byte_start")
    if scope in {"verified-range", "observed-range"} and (start is None or end is None):
        raise SourceRefError("verified-range and observed-range require byte_start and byte_end")

    record = {
        "schema": SOURCE_REF_SCHEMA,
        "source_id": source_id,
        "revision": revision,
        "content_digest": content_digest,
        "scope": scope,
        "locator": detached_locator,
        "provenance": detached_provenance,
    }
    digest = source_ref_digest(record)
    return {
        "schema": OUTPUT_SCHEMA,
        "source_ref": record,
        "source_ref_digest": digest,
    }


def _stat_signature(info: os.stat_result) -> tuple[int, ...]:
    """Fields that should remain stable while reading one regular file."""
    return (
        info.st_dev,
        info.st_ino,
        info.st_size,
        info.st_mtime_ns,
        info.st_ctime_ns,
    )


def _format_hint(prefix: bytes, path: Path) -> str:
    """Report a magic hint only; this function does not parse or validate the format."""
    if len(prefix) >= 8 and prefix[:4] == b"GGUF":
        little = struct.unpack_from("<I", prefix, 4)[0]
        if little in (2, 3):
            return f"gguf-v{little}-by-magic"
        big = struct.unpack_from(">I", prefix, 4)[0]
        if big in (2, 3):
            return f"gguf-v{big}-big-endian-by-magic"
        return "gguf-unknown-version-by-magic"
    if len(prefix) >= 8 and prefix[:4] == b"ASML":
        version = struct.unpack_from("<I", prefix, 4)[0]
        if 1 <= version <= 4:
            return f"asmbin-v{version}-by-magic"
        return "asmbin-unknown-version-by-magic"
    if path.suffix.lower() == ".asmbin":
        return "asmbin-extension-only-unverified"
    return "opaque"


def fingerprint_file(
    path: str | os.PathLike[str],
    *,
    source_id: str | None = None,
    revision: str | None = None,
) -> dict[str, Any]:
    """Hash every byte of one regular file and reject common concurrent mutations."""
    try:
        resolved = Path(path).expanduser().resolve(strict=True)
    except (OSError, RuntimeError) as exc:
        raise SourceRefError(f"cannot resolve source path: {exc}") from exc

    flags = (
        os.O_RDONLY
        | getattr(os, "O_CLOEXEC", 0)
        | getattr(os, "O_NOFOLLOW", 0)
        | getattr(os, "O_NONBLOCK", 0)
    )
    try:
        fd = os.open(resolved, flags)
    except OSError as exc:
        raise SourceRefError(f"cannot open source read-only: {exc}") from exc

    before: os.stat_result
    after: os.stat_result
    digest = hashlib.sha256()
    prefix = bytearray()
    byte_count = 0
    owned_fd: int | None = fd
    try:
        before = os.fstat(fd)
        if not stat.S_ISREG(before.st_mode):
            raise SourceRefError("source must be a regular file")
        with os.fdopen(fd, "rb", closefd=True) as stream:
            owned_fd = None
            while True:
                block = stream.read(HASH_CHUNK_BYTES)
                if not block:
                    break
                if len(prefix) < 8:
                    prefix.extend(block[: 8 - len(prefix)])
                digest.update(block)
                byte_count += len(block)
            after = os.fstat(stream.fileno())
    finally:
        if owned_fd is not None:
            os.close(owned_fd)

    if _stat_signature(before) != _stat_signature(after):
        raise SourceRefError("source changed while it was being fingerprinted; retry from a stable file")
    if byte_count != before.st_size:
        raise SourceRefError(
            f"read {byte_count} bytes but the source size was {before.st_size}; refusing an incomplete identity"
        )

    content_hex = digest.hexdigest()
    hint = _format_hint(bytes(prefix), resolved)
    ref = build_source_ref(
        content_digest=content_hex,
        source_id=source_id if source_id is not None else f"file:{resolved}",
        revision=revision if revision is not None else f"sha256:{content_hex}",
        scope="complete-object",
        locator={"path": str(resolved), "byte_length": byte_count},
        provenance={
            "adapter": "llm-asm.source-ref",
            "adapter_version": "1",
            "hash_algorithm": "sha256",
            "format_hint": hint,
        },
    )
    return ref


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Hash one complete local model file into a Structural-Vision SourceRef v1."
    )
    parser.add_argument("path", type=Path, help="local file to fingerprint")
    parser.add_argument("--source-id", help="stable source identifier (default: file:<resolved path>)")
    parser.add_argument("--revision", help="source revision label (default: sha256:<content digest>)")
    args = parser.parse_args(argv)

    try:
        result = fingerprint_file(args.path, source_id=args.source_id, revision=args.revision)
    except (OSError, SourceRefError) as exc:
        print(f"llm-asm source-ref: {exc}", file=sys.stderr)
        return 2

    json.dump(result, sys.stdout, ensure_ascii=False, sort_keys=True, indent=2)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
