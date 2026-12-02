# 00-engine (llm.asm) — Pure x86-64 NASM + Hand-Assembled GPU Machine-Code Engine
# Zero C. Zero C++. Zero libc. Zero libcuda.so. Zero nvcc/ptxas. Built ONLY with nasm + ld.

TARGET  ?= nvidia-ga10x
include targets/$(TARGET).mk

BIN     := bin
KERNELS := kernels/$(GPU_ISA)
RUNTIME := runtime

LINUX_BINS := \
	$(BIN)/asm-llm-gpu \
	$(BIN)/qwen35 \
	$(BIN)/multi-arch \
	$(BIN)/asm-llm-server \
	$(BIN)/llm-asm

CORE_BINS := $(LINUX_BINS) $(BIN)/asm-llm-gpu-os $(BIN)/BOOTX64.EFI

.PHONY: all engine linux-engine extra iso verify-static verify-linux-static test-cpu clean help FORCE

all: engine

engine: $(CORE_BINS)
	@ls -lh $(CORE_BINS)

# Reproducible Linux executables do not require external model/firmware/NVIDIA source blobs.
linux-engine: $(LINUX_BINS)
	@ls -lh $(LINUX_BINS)

$(BIN):
	mkdir -p $(BIN)

$(BIN)/asm-llm-gpu: FORCE | $(BIN)
	$(MAKE) -C $(KERNELS)/dense
	cp -f $(KERNELS)/dense/build/asm-llm-gpu $@

$(BIN)/qwen35: FORCE | $(BIN)
	$(MAKE) -C $(KERNELS)/qwen35-moe
	cp -f $(KERNELS)/qwen35-moe/build/qwen35 $@

$(BIN)/multi-arch: FORCE | $(BIN)
	$(MAKE) -C $(KERNELS)/multi-arch
	cp -f $(KERNELS)/multi-arch/build/multi-arch $@

$(BIN)/asm-llm-server: FORCE | $(BIN)
	$(MAKE) -C $(RUNTIME)/http-server
	cp -f $(RUNTIME)/http-server/build/asm-llm-server $@

$(BIN)/llm-asm: FORCE | $(BIN)
	$(MAKE) -C $(RUNTIME)/cli
	cp -f $(RUNTIME)/cli/build/llm-asm $@

$(BIN)/asm-llm-gpu-os: FORCE | $(BIN)
	$(MAKE) -C baremetal/boot-legacy/boot-iso
	cp -f baremetal/boot-legacy/boot-iso/build/asm-llm-gpu-os $@

$(BIN)/BOOTX64.EFI: FORCE | $(BIN)
	$(MAKE) -C baremetal TARGET=$(TARGET)
	cp -f baremetal/build/BOOTX64.EFI $@

iso:
	$(MAKE) -C baremetal iso TARGET=$(TARGET) GGUF="$(MODEL)" $(if $(OUT),ISO_OUT="$(OUT)",)

extra: engine
	$(MAKE) -C $(KERNELS)/dense/q4k
	$(MAKE) -C $(RUNTIME)/scheduler
	$(MAKE) -C $(KERNELS)/quant-lab
	$(MAKE) -C baremetal/boot-legacy/boot-studio

verify-linux-static: linux-engine
	@set -eu; for b in $(LINUX_BINS); do \
		echo "=== $$b ==="; \
		file "$$b"; \
		! readelf -lW "$$b" | grep -q INTERP; \
		readelf -lW "$$b" | grep GNU_STACK; \
		! readelf -lW "$$b" | grep GNU_STACK | grep -q RWE; \
	done

# Full image verification includes the UEFI target and its externally supplied firmware/model inputs.
verify-static: engine
	@for b in $(BIN)/asm-llm-gpu $(BIN)/qwen35 $(BIN)/multi-arch $(BIN)/asm-llm-server $(BIN)/llm-asm $(BIN)/asm-llm-gpu-os; do \
		echo "=== $$b ==="; \
		file "$$b"; \
		! readelf -lW "$$b" | grep -q INTERP; \
		readelf -lW "$$b" | grep GNU_STACK; \
		! readelf -lW "$$b" | grep GNU_STACK | grep -q RWE; \
	done
	@file $(BIN)/BOOTX64.EFI

test-cpu: linux-engine
	PYTHONDONTWRITEBYTECODE=1 python3 tools/test_source_ref.py
	$(MAKE) -C $(KERNELS)/dense test-gguf-cpu
	$(MAKE) -C $(KERNELS)/qwen35-moe test-model-cpu
	$(MAKE) -C $(RUNTIME)/http-server test
	$(MAKE) -C $(RUNTIME)/cli test
	$(MAKE) -C $(RUNTIME)/scheduler test

clean:
	rm -rf $(BIN)
	for d in $(KERNELS)/dense $(KERNELS)/dense/q4k $(KERNELS)/qwen35-moe $(KERNELS)/multi-arch $(KERNELS)/quant-lab $(RUNTIME)/http-server $(RUNTIME)/cli $(RUNTIME)/scheduler baremetal baremetal/boot-legacy/boot-iso baremetal/boot-legacy/boot-studio; do \
		$(MAKE) -C $$d clean 2>/dev/null || rm -rf $$d/build; \
	done

help:
	@echo "00-engine (llm.asm) targets [TARGET=$(TARGET), GPU_ISA=$(GPU_ISA)]:"
	@echo "  make                                   - Build all static pure-NASM binaries into 00-engine/bin/"
	@echo "  make iso MODEL=<file.gguf> [TARGET=..] - Build Zero-Linux bootable UEFI ISO with llm.asm TUI + nvtop HUD"
	@echo "  make extra                             - Also build q4k, scheduler, quant-lab, boot-studio"
	@echo "  make linux-engine                      - Build reproducible Linux inference/runtime binaries only"
	@echo "  make verify-linux-static              - Verify static ELF properties without external UEFI inputs"
	@echo "  make verify-static                    - Verify the full Linux + UEFI image build (requires firmware/model inputs)"
	@echo "  make test-cpu                         - Run CPU suites (GGUF readers, HTTP, CLI, scheduler)"
	@echo "  make clean                             - Remove bin/ and all build/ artifacts"
