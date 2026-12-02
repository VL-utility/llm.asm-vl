# Source identity preflight

`source_ref.py` is an explicit control-plane utility for creating the source-identity record used by Structural Vision. It is not linked into the inference executables.

## Usage

```sh
python3 00-engine/tools/source_ref.py /path/to/model.gguf \
  --source-id model:qwen3:local \
  > model.source-ref.json
```

The output wrapper contains:

- `source_ref`: the exact `structural-vision.source-ref.v1` record;
- `source_ref_digest`: SHA-256 over the schema name, a NUL separator, and canonical JSON for that record.

The record includes the SHA-256 of the complete file bytes, a `complete-object` scope, a resolved path and byte length, the selected source ID, a revision label, and adapter provenance. The default revision is `sha256:<content digest>`; callers can supply an external revision label with `--revision`.

## Evidence limits

The content digest identifies the bytes that were read. It does **not** authenticate who supplied them, prove that the file is safe, or establish that the model architecture/tensors are valid. The reported `format_hint` recognizes only a leading magic and version; it is not a parser result.

A complete file object is not necessarily a complete model. For split/sharded models, fingerprint each shard separately; a model-level manifest and a verified shard-set relation are a later contract. This v1 utility intentionally does not guess that relation.

The file is read-only and hashed in 1 MiB chunks. Device, inode, size, modification time, and change time are checked before and after reading; a detected concurrent mutation is refused. This catches common races but is not a hardware snapshot or authenticity guarantee. No hashing is performed unless the tool is explicitly invoked.
