# GGUF Model-Set Loader Contract (GMS-001)

## Status

This is the implementation contract for the next native-engine milestone. It is
not implemented yet. The engine, resident E-CPU adapter, and tokenizer still
accept one GGUF file. Split models remain unsupported by the inference path.

The contract is grounded in:

- E-CPU GGUF-001 per-file representation Ground;
- E-CPU GGR-001 complete shard-set Ground, merged at
  58cd9495fcf737f3ce982e6b26ad7b85b82355a4 (PR #10);
- E-CPU Q3SG-001 dense-Qwen3 configuration and tensor-role Grounds, merged at
  8620c49822f6599555958250c0bdc41ca866d93f (PR #11);
- the current SM86 dense loader, tokenizer, and Engine ABI v1 interfaces.

## Design constraints

1. No filename inference. Shard identity comes from GGUF split.no and
   split.count, cross-checked against an explicit artifact component list.
   00001-of-000NN filename conventions are not authority.
2. Keep ABI v1 stable. The BEGIN/NEXT/CANCEL generation contract, scheduler
   slot semantics, and HTTP serve framing do not change.
3. Keep one-file behavior stable. Existing -m MODEL.gguf remains the
   single-file path. A multi-file set uses an explicit repeated option:
   --model-shard INDEX PATH. Mixing -m and --model-shard is an error.
4. Keep each source mapping distinct. Do not concatenate files into a
   synthetic byte stream. Every tensor remains addressed relative to exactly
   one source file.
5. Fail closed. Missing/duplicate shard indices, duplicate model-wide tensor
   names, incompatible shared model geometry, unsupported codecs,
   overlapping or out-of-bounds tensor extents, and tokenizer disagreement
   refuse model initialization.
6. Separate representations from execution. A GGR-001 or Q3SG-001 match
   does not imply an executable model, correct weights, or numerical accuracy.

## Input contract

The E-CPU artifact manifest remains the authority for component path, exact
byte length, SHA-256, and provenance. It should expose each shard as a typed
model component carrying an explicit shard index; E-CPU sorts components by the
GGUF-declared index after verifying the manifest identity and file contents.

The native process receives one repeated argument per shard:

    asm-llm-gpu --model-shard 0 /models/part-a.gguf --model-shard 1 /models/part-b.gguf

Indices may arrive in any order, but must be unique and cover exactly
0 .. split.count - 1. The engine does not trust argument order or filename
suffixes. It checks every file's own split.no and split.count against the
provided index and total count.

The host must bind its backend profile to the recomputed GGR-001 aggregate
digest and, for dense Qwen3, the Q3SG-001 geometry/role identities. The engine
still validates structural invariants independently; host evidence is not a
substitute for parser bounds checks.

## Native loader architecture

Replace the single-file parser's implicit global source with a model-set
context:

- gguf_set_begin(count) allocates a checked mapping table and resets aggregate
  metadata/tensor-directory state.
- gguf_map_shard(index, path) opens and read-only maps one file, validates
  magic/version/endian/alignment/header bounds, records its base/size/end, and
  closes the descriptor only after the mapping succeeds.
- gg_parse_shard(index) parses that file into a temporary shard descriptor.
  The descriptor carries its declared split index/count, common model
  geometry, selected metadata, tokenizer array spans, and tensor entries.
- gguf_set_add_shard compares shared scalar metadata, verifies source-local
  tensor extents, rejects duplicate names in the model-wide namespace, and
  records each tensor's source-map index plus file-relative span.
- gguf_set_finalize requires complete unique shard-index coverage, matching
  architecture/geometry/codec registry, complete tensor directory, and all
  required model roles before upload is permitted.

Every size/offset calculation must use checked addition and multiplication.
For a tensor, require:

    tensor_data_offset + tensor.tensor_offset + tensor.encoded_bytes <= mapped_file_size

The final source pointer is:

    shard_map[index].base + tensor_data_offset + tensor.tensor_offset

The upload path may keep the existing gt.src fast path if it is populated
only after aggregate admission and its mapping is pinned for the model
lifetime. A more explicit source_map_index + source_offset representation
is preferable if it simplifies auditing and recovery. In either case, no
tensor may outlive its backing mapping.

## Tokenizer agreement is a separate admission gate

The current tokenizer_gguf.asm consumes global token and merge arrays
produced by the GGUF loader. GGR-001 compares ARRAY element type and count,
not array payload bytes; therefore it is insufficient to choose one shard's
tokenizer data.

Before gg_tokenizer_init:

1. Require the tokenizer metadata needed by the selected tokenizer profile in
   every shard.
2. Require matching ARRAY element types and counts.
3. Compare the actual token, token-type, and merge payload bytes across all
   shard copies, including their exact decoded/encoded boundaries.
4. If arrays disagree, are absent where required, or cannot be decoded without
   ambiguity, refuse the set.
5. Only then bind one canonical tokenizer view for the current tokenizer
   implementation.

Do not equate matching vocabulary size with token ID equivalence. The
byte-for-byte check is a necessary structural condition for reusing one
tokenizer view; Unicode decoding, special-token policy, byte fallback, merge
ranking, and chat-template behavior still require their own tests.

## Tensor namespace and role binding

The model-wide directory is keyed by tensor name, not by shard-local ordinal.
For each entry preserve:

- model-wide tensor name;
- GGML type and dimensions in native ne[0]-contiguous order;
- shard index;
- source content digest / verified artifact component identity;
- file-relative tensor data offset;
- checked encoded byte extent;
- alias target, only when its semantics are local to and validated within the
  same source file.

For the first multi-shard vertical slice, admit only dense Qwen3 and reuse the
Q3SG-001 role profile. Required roles must resolve exactly once across the
global namespace, have the expected GGML-order dimensions, and map to a
backend-supported codec. A missing role or duplicate role is not repaired by
guessing another tensor.

Cross-file equality of local offsets is never alias evidence. The output-head
tie rule may be marked as unobservable; it must not be promoted to a storage
alias merely because two shard files contain the same local byte offset.

Qwen3-MoE and Qwen3.5 recurrent/MoE remain separate follow-on profiles. Their
expert segmentation, router, DeltaNet/KV state, and recurrent cache geometry
must not be routed through the dense-Qwen3 profile.

## Mapping lifetime and memory behavior

All shard mappings remain read-only and pinned until every pointer derived
from them is no longer reachable. The conservative first implementation keeps
the complete set mapped until model shutdown. A later optimization may copy
tokenizer payloads into owned memory and unmap files after weight upload, but
only after a lifetime proof and memory-pressure tests.

The implementation must not assume that one large virtual mapping is always
available. Map each shard independently, check address arithmetic, handle
partial mapping failure by unwinding previously acquired mappings, and leave
the model uninitialized on any error.

## Required tests

The first implementation is not complete without tests for:

- one-file -m regression;
- two or more shards supplied out of order;
- missing and duplicate indices;
- GGUF header/index disagreement;
- inconsistent split.count, architecture, alignment, and common geometry;
- duplicate tensor names across files;
- all required Q3 roles distributed across different shards;
- incorrect role shape and unsupported tensor codec;
- tensor source-pointer resolution and file-boundary checks;
- same local offset in different shards not being treated as an alias;
- equal tokenizer arrays with different header offsets;
- different tokenizer bytes with equal counts being refused;
- partial map failure unwinding all prior mappings;
- stable Engine ABI v1 request/receipt behavior.

Synthetic test files should be generated from small explicit tensor and
metadata descriptors. At least one independently sourced, pinned split GGUF
fixture must later be used for an integration test. A successful parse or
upload is not, by itself, numerical qualification.

## Implementation order

1. Implement and test the indexed model-set CLI argument parser.
2. Add a bounded shard mapping table with complete unwind behavior.
3. Refactor the GGUF parser into per-file parse plus aggregate finalize phases.
4. Route global tensor addresses through their source mapping.
5. Add tokenizer-array byte comparison and canonical tokenizer binding.
6. Add the dense-Qwen3 Q3SG-001 role gate.
7. Generalize E-CPU LLM-HOST-001 to validate all shard components and pass
   repeated CLI arguments; keep single-file behavior unchanged.
8. Run numerical reference tests on a known model before considering any
   backend profile executable for split GGUF.

Engine ABI v1 remains unchanged throughout this sequence.
