"""Conformance and file-stability tests for the explicit source-ref preflight tool."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from source_ref import (
    SOURCE_REF_SCHEMA,
    SourceRefError,
    build_source_ref,
    fingerprint_file,
    source_ref_digest,
)

TOOL_DIR = Path(__file__).resolve().parent
SCRIPT = TOOL_DIR / "source_ref.py"


class SourceRefTests(unittest.TestCase):
    def test_structural_vision_source_ref_v1_vector(self):
        # Same fixture and identity fields used by Structural-Vision's
        # tests/test_contracts.py::source_ref helper.
        content_digest = hashlib.sha256(b"same").hexdigest()
        self.assertEqual(
            content_digest,
            "0967115f2813a3541eaef77de9d9d5773f1c0c04314b0bbfe4ff3b3b1c55b5d5",
        )
        record = build_source_ref(
            content_digest=content_digest,
            source_id="fixture:one",
            revision="r1",
            scope="complete-inline-bytes",
            locator={},
            provenance={"adapter": "test"},
        )
        self.assertEqual(record["source_ref"]["schema"], SOURCE_REF_SCHEMA)
        self.assertEqual(
            record["source_ref_digest"],
            "f7f60bc64a27bd487bfc7cf5e8602ff8ccd1fd580f4349b72f9b1756abe8bc99",
        )
        self.assertEqual(record["source_ref_digest"], source_ref_digest(record["source_ref"]))

    def test_identity_changes_with_bytes_scope_or_provenance(self):
        base = build_source_ref(
            content_digest=hashlib.sha256(b"same").hexdigest(),
            source_id="fixture:one", revision="r1",
            scope="complete-inline-bytes", locator={}, provenance={"adapter": "test"},
        )
        changed_bytes = build_source_ref(
            content_digest=hashlib.sha256(b"changed").hexdigest(),
            source_id="fixture:one", revision="r1",
            scope="complete-inline-bytes", locator={}, provenance={"adapter": "test"},
        )
        changed_scope = build_source_ref(
            content_digest=hashlib.sha256(b"same").hexdigest(),
            source_id="fixture:one", revision="r1",
            scope="synthetic-fixture", locator={}, provenance={"adapter": "test"},
        )
        changed_provenance = build_source_ref(
            content_digest=hashlib.sha256(b"same").hexdigest(),
            source_id="fixture:one", revision="r1",
            scope="complete-inline-bytes", locator={}, provenance={"adapter": "other"},
        )
        digests = {
            base["source_ref_digest"],
            changed_bytes["source_ref_digest"],
            changed_scope["source_ref_digest"],
            changed_provenance["source_ref_digest"],
        }
        self.assertEqual(len(digests), 4)

    def test_ranges_require_and_validate_coordinates(self):
        with self.assertRaisesRegex(SourceRefError, "require byte_start"):
            build_source_ref(
                content_digest=hashlib.sha256(b"x").hexdigest(),
                source_id="s", revision="r", scope="verified-range",
                locator={}, provenance={},
            )
        with self.assertRaisesRegex(SourceRefError, "greater than or equal"):
            build_source_ref(
                content_digest=hashlib.sha256(b"x").hexdigest(),
                source_id="s", revision="r", scope="observed-range",
                locator={"byte_start": 9, "byte_end": 3}, provenance={},
            )

    def test_streaming_file_fingerprint_and_magic_hint(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "fixture.gguf"
            data = b"GGUF" + (3).to_bytes(4, "little") + bytes(range(256)) * 9000 + b"tail"
            path.write_bytes(data)
            result = fingerprint_file(path, source_id="model:test", revision="test-rev")
            ref = result["source_ref"]
            self.assertEqual(ref["content_digest"], hashlib.sha256(data).hexdigest())
            self.assertEqual(ref["source_id"], "model:test")
            self.assertEqual(ref["revision"], "test-rev")
            self.assertEqual(ref["scope"], "complete-object")
            self.assertEqual(ref["locator"]["byte_length"], len(data))
            self.assertEqual(ref["provenance"]["format_hint"], "gguf-v3-by-magic")
            self.assertEqual(result["source_ref_digest"], source_ref_digest(ref))

    def test_big_endian_gguf_is_only_reported_as_a_hint(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "big-endian.gguf"
            path.write_bytes(b"GGUF" + (2).to_bytes(4, "big") + b"not parsed")
            result = fingerprint_file(path)
            self.assertEqual(
                result["source_ref"]["provenance"]["format_hint"],
                "gguf-v2-big-endian-by-magic",
            )

    def test_cli_emits_deterministic_source_ref_wrapper(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "weights.asmbin"
            data = b"ASML" + (4).to_bytes(4, "little") + b"model bytes"
            path.write_bytes(data)
            first = subprocess.run(
                [sys.executable, str(SCRIPT), str(path), "--source-id", "fixture:model", "--revision", "r4"],
                check=True, capture_output=True, text=True,
            )
            second = subprocess.run(
                [sys.executable, str(SCRIPT), str(path), "--source-id", "fixture:model", "--revision", "r4"],
                check=True, capture_output=True, text=True,
            )
            left, right = json.loads(first.stdout), json.loads(second.stdout)
            self.assertEqual(left, right)
            self.assertEqual(left["source_ref"]["provenance"]["format_hint"], "asmbin-v4-by-magic")
            self.assertEqual(left["source_ref"]["content_digest"], hashlib.sha256(data).hexdigest())

    def test_non_regular_source_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            with self.assertRaisesRegex(SourceRefError, "regular file"):
                fingerprint_file(temp)


if __name__ == "__main__":
    unittest.main(verbosity=2)
