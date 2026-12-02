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
| [E-CPU](https://github.com/VL-utility/E-CPU) | `74408de46f5fd078277e9ff5708d16f67ea56701` | Data Grounds, declared interpretation lenses, HFG/MWS model Grounds, intention-formed processors, M2 computational hosting, and the new resident llm.asm Engine ABI v1 adapter | Host and artifact/request/receipt control plane; optional Structural-Vision SourceRef validation; the adapter is one replaceable realizer, not model correctness or a portable session. See [LLM-HOST-001](https://github.com/VL-utility/E-CPU/blob/main/docs/LLM_ASM_HOST.md). |
| [The-Virtual-Layer](https://github.com/VL-utility/The-Virtual-Layer) | `bfacbd827e03039090105cd0840daddb040c2c64` | Zero-dependency Rust nucleus, C ABI, portable WASM subset, canonical digests, byte-level operations, and compact state capsules | Candidate portable verifier/reference implementation for low-level contracts. No Rust dependency is introduced into NASM executables. |
| [VL-64](https://github.com/VL-utility/VL-64) | `e3242bcf5cb51bd54b3b195f4b2148128169380d` | Bounded 65,536-byte profile, compact byte Grounds, addressable state, and constrained navigation experiments | Resource-bounded design and test profile; useful for firmware, embedded, and constrained-memory targets. |
| [VL-I](https://github.com/VL-utility/VL-I) | `9ccd0efa3037da6f5709ffd0865a517a2f3c9a65` | Model Grounds, neural graph/tensor observation, Qwen architecture experiments, causal state, and pretrained range evidence | Model-family and recurrent-state reference. Preserve explicit evidence scope; selected-head parity must not be presented as full-model parity. |
| [Virtual-Ground-Interpreter](https://github.com/VL-utility/Virtual-Ground-Interpreter) | `49b5cafc2e71af23f1677e4cadef95b4a1c4a2f6` | Historical interpreter experiments and invariant-space research, including explicit conjecture records | Research input for experiments and counterexamples. Conjectures and exploratory results remain labeled as such until independently proved and reproduced. |


### E-CPU as a model host — first seam implemented

The first concrete host integration is now present in E-CPU main at commit `74408de46f5fd078277e9ff5708d16f67ea56701`:

- `mailcpu.llm_asm_host.LlmAsmEngineAdapter` implements E-CPU's existing M2 `ComputationalBackendAdapter` and launches a resident engine with `-m MODEL --gpu INDEX --serve-abi`.
- E-CPU separately binds the model artifact manifest, optional Structural-Vision `SourceRef v1`, adapter-source digest, and engine-executable digest.
- One process is bound to one E-CPU `workload_id`; generation requests are serialized, bounded, and returned with an E-CPU `EXECUTED` receipt.
- Protocol fixture tests cover frame exchange, token accumulation, EOS/cancel, timeout, process desynchronization, workload isolation, and SourceRef mismatch. They are not a real GPU/model qualification.
- The adapter is a trusted local host, not an OS sandbox or capability broker. Hypervisor-controlled Virtual Layer execution continues through E-CPU's existing transit path, whose current operator factory requires a deterministic pure backend profile.

This is an important hosting boundary, but it does **not** yet admit a semantic Model Ground. It verifies file identity and source-evidence binding; it does not independently parse GGUF/ASMBIN into a versioned tensor/tokenizer lens, prove architecture support, or qualify kernel/model equivalence. It also does not export K/V or Qwen3.5 recurrent state. These remain explicit next obligations, not implied capabilities.

### Composition rule

Use the smallest upstream contract that solves a concrete engine problem. Record the upstream repository and commit used by each adopted definition or test oracle. Preserve the source repository as the authority for its theorem or implementation. If a local adapter changes semantics, that adapter needs its own tests and a documented refinement relation.

## 5. Bottom-up refactor sequence

### Step 0 — Make the current engine continuously testable

Build the reproducible Linux inference/runtime binaries, inspect their static ELF properties, and run CPU-only suites in CI. Include the existing synthetic GGUF v2/v3 reader and tokenizer fixtures for both dense and Qwen3.5 paths. Keep the full UEFI image build as a separate target: its production manifest currently consumes externally supplied model weights, GPU firmware, and a pinned NVIDIA source checkout that a clean CI runner does not have.

### Step 1 — Source identity and safe spans

Establish one source-evidence record for every model input: immutable revision/digest, byte length, declared coverage, and verified ranges. The explicit `00-engine/tools/source_ref.py` preflight now emits the upstream `Structural-Vision SourceRef v1` shape, hashes complete files in bounded chunks, and computes the same schema-domain-separated canonical digest. Its test pins the known SourceRef vector from Structural-Vision; no hash is computed at inference startup. Carry-checked mapping-end calculations are enforced in both native GGUF readers, with a synthetic near-address-space-limit regression test for the dense parser. Continue with shared span/tensor-range semantics. A complete file object is not necessarily a complete multi-shard model, and a digest does not authenticate its origin.

### Step 2 — Representation and lens contracts

Describe GGUF and each ASMBIN version separately. Make tensor extents, alignment, block codecs, tokenizer vocabulary, and model configuration explicit. A conversion or layout change is a lens with a stated equivalence target and numerical tests—not a filename convention.

### Step 3 — Model Ground and capability admission

Introduce a versioned, backend-independent model Ground. It declares the architecture, tensor/state geometry, supported transitions, invariants, and required backend capabilities. Unsupported architectures or state layouts refuse before device submission.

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

The immediate patch does two things only:

- adds a Linux-only static build gate and CPU-only test gates to repository CI, avoiding external production UEFI artifacts;
- adds overflow-safe mapping-end checks to both native GGUF readers and a regression test for the dense parser's wrapped-span rejection;
- adds an opt-in, streaming source-ref preflight tool with a conformance vector copied from Structural-Vision's contract tests;
- includes the existing dense and Qwen3.5 synthetic GGUF/tokenizer suites in the CPU test target;
- records the source-pinned integration map and bottom-up sequence here.

It deliberately does **not** change tensor interpretation, model numerics, GPU submission, Engine ABI v1, or scheduler semantics. Those changes can then be introduced one contract at a time against a continuously built baseline.
