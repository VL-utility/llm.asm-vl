# VL architecture boundaries for llm.asm

**Status:** integration architecture and refactor sequence. This document defines intended contracts; it does not claim that every layer below is already implemented in the engine.

**Reviewed target:** `VL-utility/llm.asm-vl`, default-branch foundation merge `35d44eb385e62679b4d5e39a28716da44e5eeab5` (2026-12-02).

## 1. Governing principle

`llm.asm` is a high-performance **realizer** of model transitions. It should not become the authority for what a model file means, what an observer is asking, or whether an interpretation is justified.

The low-level execution ethos remains intact:

- NASM and direct system/hardware interfaces at the execution boundary.
- No mandatory libc, CUDA runtime, Python, Rust, or network dependency in inference binaries.
- Exact bounds checks, explicit address spaces, deterministic reference paths, and reproducible numerical evidence.
- Backend-specific implementation is permitted; backend-specific *meaning* is not.

The VL repositories supply mathematical and semantic contracts above the engine. They should be composed through stable, versioned boundaries—not copied wholesale into the hot path.

## 2. The end-to-end object chain

The intended chain is:

```text
source bytes
    │
    ▼
SourceRef ───────── exact identity, revision, digest, scope, locator, provenance
    │
    ▼
Representation / Lens ── GGUF, ASMBIN, tokenizer view, tensor layout
    │
    ▼
Model Ground ─────────── architecture, state space, transitions, invariants
    │
    ▼
Observer Intention ───── requested task, observable result, horizon, budget
    │
    ▼
Plan ─────────────────── prefill/decode work, KV state, cache, scheduling
    │
    ▼
Realizer ─────────────── CPU, SM86 GPU, UEFI bare metal, later ISA backends
    │
    ▼
Receipt + replay state ─ result, source/model identity, execution evidence, cost
```

These are distinct objects. A valid byte digest does not prove a format interpretation. A valid GGUF parse does not prove that a requested model architecture is supported. A numerically correct kernel does not prove that a particular model snapshot was loaded. A generated token stream does not, by itself, establish that the requested task was solved.

This separation also preserves the two failure classes developed in VL-Math:

1. **Epistemic failure:** the selected predictor/realizer produced a wrong result despite having the distinctions needed for the task.
2. **Representational failure:** the available encoding, observer view, tokenizer, or model description erased a distinction needed by the task.

They require different repairs. Better sampling cannot restore information discarded by a lossy representation.

## 3. Mapping onto the existing engine

| Layer | Existing engine surface | Contract still needed |
|---|---|---|
| L0 — source evidence | Model file mapping; GGUF/ASMBIN readers; UEFI manifest, length, and CRC checks; opt-in `SourceRef v1` preflight; E-CPU composite artifact manifest | Bind the same exact model component to source digest, coverage scope, artifact identity, and provenance without treating a digest as authenticity |
| L1 — representation | GGUF metadata/tensor directory, ASMBIN versions, tokenizer vocabulary and token IDs, quantized row layouts | Explicit format/version, tensor-span, codec, tokenizer, and transformation identities; never infer equivalence from matching names |
| L2 — model Ground | Architecture dispatch, model dimensions, RoPE/attention geometry, Qwen3.5 recurrent state, KV layout, kernel capabilities | A versioned model description with explicit supported transitions and invariants |
| L3 — observer intention | Engine ABI v1 `BEGIN` (max tokens, temperature, rendered UTF-8), `NEXT`, `CANCEL`; HTTP request parser; E-CPU `ComputationalHostRequest` | A richer task object that binds the prompt/input source, requested observation, sampling/stop policy, horizon, and resource budget; the current E-CPU request is a first operation envelope, not yet full `ObserverIntention` equivalence |
| L4 — planning/state | Paged KV scheduler, prefix/radix cache, continuous batching, speculative verification, per-slot versions | Plan/receipt linkage to model Ground, KV representation, sequence identity, and budget |
| L5 — realization | Dense, multi-architecture, and Qwen3.5 SM86 engines; Linux static runtime; UEFI/GPU HAL; E-CPU `LocalComputationalHost` + resident Engine ABI v1 adapter | Capability admission and a common realization record while preserving each backend's native implementation; current E-CPU bridge requires one Linux x86-64 process per workload |
| L6 — evidence/replay | READY counts, token frames, diagnostics, native tests, parity harnesses, benchmark output; E-CPU `ComputationalHostReceipt` (`EXECUTED`) | A durable, independently qualified receipt that binds exact inputs and model revision to the plan, backend, state transition, result, and measured costs; current `EXECUTED` receipt is identity/output evidence, not commit or correctness proof |

### Engine ABI v1 is a compatibility boundary

The existing server/backend protocol has a 16-byte little-endian frame header:

- `u32 kind`
- `u32 payload length`
- `u64 request ID`

Commands are `BEGIN`, `NEXT`, and `CANCEL`; replies include `READY`, `TOKEN`, `END`, `ACK`, and `ERROR`. The three resident model backends include the same `engine_abi.inc` and `engine_abi_io.inc` definitions.

This protocol is useful and should remain supported. It is not yet a complete VL task contract: `READY` reports prompt and cached-token counts, while model source identity, format interpretation, full execution budget, backend capabilities, and replay evidence live elsewhere or are implicit. The next protocol evolution should therefore be additive and versioned; it must not silently reinterpret existing v1 payloads.

The scheduler ABI is a separate native contract. Its one-owner-per-arena rule, borrowed-KV lifetime, slot version invalidation, whole-prefill-chunk reservation, and allocation-failure behavior are execution invariants—not optional documentation.

## 4. What each companion repository contributes

The following are the roles established by inspecting the current default-branch source trees and selected implementation documents. They are not claims that these repositories are runtime dependencies.

| Repository | Reviewed main SHA (2026-12-02) | Reusable contribution | How llm.asm should consume it |
|---|---|---|---|
| [VL-Math](https://github.com/VL-utility/VL-Math) | `cb0f3a05f287745ee404467273c52ec31452cf89` | Lean definitions for carrier-level structures, representations, observers, representation transformations, and task-relative prediction adequacy | Formal authority for the distinctions between source, encoding, observer view, and task. Its current results are extensional; they do not by themselves prove computability or performance. |
| [VL-Buildout](https://github.com/VL-utility/VL-Buildout) | `aa0e13dc0efefa0bbb9e7b5052ee7cd8f615d16d` | Exact observer quotients, fiber factorization, action sufficiency, weighted Hankel realization, counterexample refinement, cost vectors, and deterministic experiment/replay | Independent algorithmic and test-oracle source for planning, equivalence, and observer reduction. Keep heavyweight research algorithms outside the inference hot path. |
| [Structural-Vision](https://github.com/VL-utility/Structural-Vision) | `dd72a6fed86b33f2d27ba10037f86c6c8adac8b8` | Canonical `SourceRef`, `GroundSpec`, `LensSpec`, `ObserverIntention`, `ResourceVector`, evidence, memory, and realization contracts | Primary semantic integration surface. Define adapters at the boundary; do not fork a second incompatible set of contract types. |
| [E-CPU](https://github.com/VL-utility/E-CPU) | `a4700daa145250cbc7d8ff26fdb68f99b55167a0` | Data Grounds, HFG/MWS model descriptions, M2 computational hosting, resident llm.asm ABI adapter, GGUF-001 representation Ground, MWS-003 packed GGML snapshots, MWS-004 initial GGML dequantization lens, GGUF-HFG-001 configuration crosswalk, and dense/MoE Qwen3 tensor-role Grounds | Host/artifact/request/receipt control plane; SourceRef and exact GGUF identity; packed tensor byte navigation; initial source-pinned block dequantization; Qwen3 geometry and role maps; MoE expert split segments. Still not full tokenizer semantics, cross-format payload equivalence, complete dequantization coverage, numerical/operator qualification, or portable recurrent state. See [LLM-HOST-001](https://github.com/VL-utility/E-CPU/blob/main/docs/LLM_ASM_HOST.md), [GGUF-001](https://github.com/VL-utility/E-CPU/blob/main/docs/GGUF_REPRESENTATION_GGF001.md), [MWS-003](https://github.com/VL-utility/E-CPU/blob/main/docs/PACKED_GGML_WEIGHT_GROUND_MWS003.md), [GGUF-HFG-001](https://github.com/VL-utility/E-CPU/blob/main/docs/GGUF_HF_QWEN3MOE_CROSSWALK_001.md), [QWEN3-ROLE-001](https://github.com/VL-utility/E-CPU/blob/main/docs/QWEN3_TENSOR_ROLE_GROUND.md), and [GGUF-HFG-002](https://github.com/VL-utility/E-CPU/blob/main/docs/GGUF_HF_QWEN3MOE_TENSOR_ROLES_001.md). |
| [The-Virtual-Layer](https://github.com/VL-utility/The-Virtual-Layer) | `bfacbd827e03039090105cd0840daddb040c2c64` | Zero-dependency Rust nucleus, C ABI, portable WASM subset, canonical digests, byte-level operations, and compact state capsules | Candidate portable verifier/reference implementation for low-level contracts. No Rust dependency is introduced into NASM executables. |
| [VL-64](https://github.com/VL-utility/VL-64) | `e3242bcf5cb51bd54b3b195f4b2148128169380d` | Bounded 65,536-byte profile, compact byte Grounds, addressable state, and constrained navigation experiments | Resource-bounded design and test profile; useful for firmware, embedded, and constrained-memory targets. |
| [VL-I](https://github.com/VL-utility/VL-I) | `9ccd0efa3037da6f5709ffd0865a517a2f3c9a65` | Model Grounds, neural graph/tensor observation, Qwen architecture experiments, causal state, and pretrained range evidence | Model-family and recurrent-state reference. Preserve explicit evidence scope; selected-head parity must not be presented as full-model parity. |
| [Virtual-Ground-Interpreter](https://github.com/VL-utility/Virtual-Ground-Interpreter) | `49b5cafc2e71af23f1677e4cadef95b4a1c4a2f6` | Historical interpreter experiments and invariant-space research, including explicit conjecture records | Research input for experiments and counterexamples. Conjectures and exploratory results remain labeled as such until independently proved and reproduced. |


### E-CPU as a model host — identity, representation, roles, and realization

The resident host, GGUF representation Ground, packed-weight snapshot, Qwen3-MoE configuration crosswalk, and combined dense/MoE tensor-role/dequantization integration are merged in E-CPU main at commits `74408de46f5fd078277e9ff5708d16f67ea56701`, `6c1d6f0412c16559aecdd8d221c9253dcae12959`, `1d7bd4b827fd9b66c1ad97dc0da84d9d79f259b9`, `c33e967b1954c8cd86a14b834ea02f7a614f36d3`, and `a4700daa145250cbc7d8ff26fdb68f99b55167a0`.

**LLM-HOST-001 — resident process realization:**
- `mailcpu.llm_asm_host.LlmAsmEngineAdapter` implements E-CPU's M2 `ComputationalBackendAdapter` and launches a resident process through Engine ABI v1.
- E-CPU separately binds the model artifact, optional Structural-Vision SourceRef, adapter source digest, engine executable digest, workload identity, request and EXECUTED receipt.
- One resident process is pinned to one E-CPU workload and one serialized generation stream.
- It is a trusted local host, not an OS sandbox or capability broker. Hypervisor-controlled execution still uses E-CPU's receiver-authorized transit path.
- Protocol fixtures validate the process boundary; they are not a real GPU/model qualification.

**GGUF-001 and MWS-003 — representation and packed byte space:**
- GGUF-001 parses bounded GGUF v2/v3 metadata and tensor directories with a source-pinned GGML codec registry.
- The Ground records native `ne[0])-contiguous dimensions, block geometry, exact byte extents, aliases and source-bound file offsets. Unknown/retired codes remain opaque.
- MWS-003 stores exact packed tensor spans in E-CPU's existing content-addressed ComputationalObjectStore and supports row/block navigation of raw code/scale bytes.
- This remains a packed-byte parameter space, not scalar F32 MWS. No dequantization is implied by a block address.

**GGUF-HFG-001 — Qwen3-MoE configuration correspondence:**
- Source-pinned GGUF metadata is compared with E-CPU's HFG Qwen3-MoE configuration for block/context/width/FFN/expert/head/norm/RoPE/vocabulary geometry.
- Missing/mismatched fields refuse. Optional activation and expert normalization fields remain unresolved when the producer does not serialize them.
- The correspondence binds both Ground identities and preserves the HFG evidence grade. It is configuration-only, not semantic Model Ground admission.

**QWEN3-ROLE-001 and GGUF-HFG-002 — family-specific tensor-role Grounds:**
- Dense Qwen3 has a source-pinned loader role/shape Ground for embeddings, normalization, attention/QKV and dense MLP tensors, using the shared Qwen3 GGUF/HFG geometry crosswalk.
- Qwen3-MoE uses a separate HFR header-observed tensor-role map for attention, normalization, router and expert gate/up/down tensors. It refuses config-only tensor inventory.
- The MoE gate/up conversion is represented as per-expert strided HFR source spans, not as two misleading contiguous halves of the aggregated source tensor.
- Both role maps can bind MWS-003 packed snapshot identities/content digests. This binds exact packed objects to role addresses; it does not compare those bytes with HF checkpoint values or establish the numerical operator.

**MWS-004 — initial GGML dequantization lens:**
- E-CPU main now includes a source-pinned dequantization lens for an initial subset of GGML block formats, with independent reference vectors/tests.
- This is the start of codec-level Ground, not complete GGML quantization coverage. Unsupported qtypes must remain raw packed objects and refuse scalar interpretation.

These layers must not be conflated:

1. **Source identity:** which exact bytes were admitted and with what coverage/provenance.
2. **Representation Ground:** how bytes encode metadata, tensor coordinates and packed blocks.
3. **Configuration correspondence:** which source-pinned architectural facts agree across GGUF and HFG.
4. **Tensor-role Ground:** which exact tensor names/shapes/byte objects correspond to a declared model-family loader role.
5. **Numerical Ground:** whether a pinned decoder/operator produces qualified values and state transitions.
6. **Realization and recovery:** whether a backend executes the admitted intention and whether its state is portable/recoverable.

The first four layers and an initial subset of the fifth are now represented in E-CPU. They do not prove full model semantics, HF↔GGUF payload equivalence, correct neural output, complete quantized format coverage, or Qwen3.5 K/V/DeltaNet portable state. A successful process start, immutable packed snapshot or complete role-shape map does not establish correct neural execution.

**Multi-shard frontier (2026-12-02):** E-CPU's GGUF-001 remains a per-file parser, while its higher-level structural chain now has two merged stages. [GGR-001 / PR #10](https://github.com/VL-utility/E-CPU/pull/10), merge commit [58cd949](https://github.com/VL-utility/E-CPU/commit/58cd9495fcf737f3ce982e6b26ad7b85b82355a4), composes typed per-file Grounds, requires complete unique shard-index coverage, checks shared format/scalar metadata, compares selected ARRAY metadata only by element type/count, rejects duplicate model-wide tensor names, and binds every shard source and representation digest. [Q3SG-001 / PR #11](https://github.com/VL-utility/E-CPU/pull/11), merge commit [8620c49](https://github.com/VL-utility/E-CPU/commit/8620c49822f6599555958250cbdc41ca866d93f), reuses the source-pinned dense-Qwen3 HFG geometry and tensor-role catalogue across that model-wide namespace; each observed role resolves to its exact shard and file-local address. [GMS-001 preflight / PR #12](https://github.com/VL-utility/E-CPU/pull/12), merge commit [ebe684a](https://github.com/VL-utility/E-CPU/commit/ebe684a5cdc8e289cc4f2980c5d4bc47962b18dc), now independently verifies explicit manifest component↔split-index bindings, re-hashes every shard, reconstructs GGR/Q3SG evidence, and requires the backend profile to bind the artifact, aggregate, crosswalk, and role identities. It is a preflight only and its `execution_admitted` result is always false. Token array bytes are not compared by these Grounds, and neither structural layer proves weight equality, tokenizer semantics, operator meaning, or numerical execution.

The native SM86 loader still opens one `-m` file and the tokenizer consumes one GGUF token/merge table; E-CPU LLM-HOST-001 also binds one model component. Split inference therefore remains refused. The next boundary is specified in [GMS-001: GGUF Model-Set Loader](GGUF_MODEL_SET_LOADER_SPEC.md): repeated indexed `--model-shard INDEX PATH` inputs, independent pinned read-only mappings, a model-wide tensor namespace with source-map indices, byte-for-byte tokenizer-array agreement before selecting one tokenizer view, and a dense-Qwen3-only first execution profile. This contract is not an implementation or an admission to the existing runtime; Engine ABI v1 stays unchanged.

### Composition rule

Use the smallest upstream contract that solves a concrete engine problem. Record the upstream repository and commit used by each adopted definition or test oracle. Preserve the source repository as the authority for its theorem or implementation. If a local adapter changes semantics, that adapter needs its own tests and a documented refinement relation.

## 5. Bottom-up refactor sequence

### Step 0 — Make the current engine continuously testable

Build the reproducible Linux inference/runtime binaries, inspect their static ELF properties, and run CPU-only suites in CI. Include the existing synthetic GGUF v2/v3 reader and tokenizer fixtures for both dense and Qwen3.5 paths. Keep the full UEFI image build as a separate target: its production manifest currently consumes externally supplied model weights, GPU firmware, and a pinned NVIDIA source checkout that a clean CI runner does not have.

### Step 1 — Source identity and safe spans

Establish one source-evidence record for every model input: immutable revision/digest, byte length, declared coverage, and verified ranges. The explicit `00-engine/tools/source_ref.py` preflight emits the upstream `Structural-Vision SourceRef v1` shape. E-CPU verifies that record against its artifact manifest. Carry-checked mapping-end calculations are enforced in both native GGUF readers. A complete file object is not necessarily a complete multi-shard model, and a digest does not authenticate its origin.

### Step 2 — Representation and lens contracts

GGUF v2/v3 metadata and tensor-directory geometry have a bounded, source-pinned per-file representation Ground in E-CPU. GGR-001 composes the complete set and provides a model-wide tensor namespace; Q3SG-001 matches dense-Qwen3 configuration geometry and reuses the existing role/shape profile across shards; E-CPU GMS-001 preflight now verifies explicit artifact component bindings and the complete structural evidence chain. All remain structural: tokenizer ARRAY type/count agreement is not token payload equivalence, mapped tensor roles are not verified parameter values, and the preflight does not admit execution. The native implementation boundary is specified in [GMS-001](GGUF_MODEL_SET_LOADER_SPEC.md). Split-shard tokenizer byte comparison, the multi-file source-map loader, resident host launch integration, and ASMBIN version contracts remain to be implemented and tested. A conversion or layout change is a lens with a stated equivalence target and numerical tests—not a filename convention.

### Step 3 — Model Ground and capability admission

Advance the family-specific role/shape Grounds into a versioned, backend-independent semantic Model Ground by resolving operator dependencies, tensor semantics, tokenizer behavior, state geometry, supported transitions, invariants, and required backend capabilities. The current role maps cover names/shapes/byte addresses but do not establish payload equality or numerical operator behavior. Translation must remain evidence-bearing and partial where metadata is insufficient.

### Step 4 — Task-relative observer intention

Bind a request to the model Ground, exact input/tokenization view, requested output, generation horizon, sampling policy, stop behavior, and resource ceiling. Use task-relative adequacy: preserve distinctions needed by the requested observation, not every possible distinction. Do not claim a perfect prediction where the task target is not constant on the observer's fibers.

### Step 5 — Scheduler and state realization

Connect the intention to prefill/decode plans, KV format, prefix reuse, cache ownership, and speculative verification. Make every state transition conditional on the admitted plan and current slot version. Keep scheduler memory semantics independent of any one model implementation.

### Step 6 — Receipts, replay, and refinement

Return an execution receipt binding source, representation, Ground, intention, plan, backend, state revision, result, and measured resource vector. Use counterexamples to distinguish an implementation bug from missing representation or insufficient observation. Preserve a deterministic reference path for every accepted optimization.

## 6. Non-negotiable invariants

1. **Source authority:** the original model bytes remain authoritative; interpretations point back to exact source spans.
2. **No semantic guessing:** unknown architecture, quantization, tensor shape, or state representation is rejected or marked unknown—not silently coerced.
3. **Separate losses:** source-to-code loss and code-to-observer loss are independently represented.
4. **Task-relative correctness:** an observer may discard irrelevant distinctions, but it must preserve every distinction required by the declared task.
5. **No accidental ABI break:** Engine ABI v1 remains valid while a future version is introduced and tested independently.
6. **Explicit ownership:** every memory mapping, GPU/DMA address, KV page, cache pin, and borrowed pointer has an owner and a lifetime.
7. **Bounded execution:** all lengths, products, address calculations, allocations, loop bounds, and resource costs are checked before use.
8. **Evidence-scoped claims:** a CPU mock proves protocol behavior; a kernel parity test proves only its tested operator/model range; a hardware run proves only the declared device and configuration.
9. **Dependency discipline:** research/control-plane libraries may validate or plan, but the low-level engine remains buildable and runnable without them.
10. **Reproducible refinement:** every optimization keeps a reference implementation, a differential test, and a record of the exact source revision.

## 7. First implementation boundary

The integrated foundation now has three independently versioned boundaries:

- source identity: Structural-Vision SourceRef v1 and the E-CPU composite artifact manifest;
- representation: E-CPU GGUF-001 metadata/tensor-directory Ground and the explicit backend descriptor binding;
- realization: resident llm.asm Engine ABI v1 hosted by E-CPU M2.

The remaining semantic Model Ground, packed Weight Ground, numerical/device qualification, observer-intention binding, and portable recurrent/KV state are deliberately not claimed.
