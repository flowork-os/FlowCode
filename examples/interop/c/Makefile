CC ?= gcc
CFLAGS ?= -std=c11 -O2 -Wall -Wextra -Wpedantic -Werror
REPO_ROOT := $(abspath ../../..)
FFI_DIR := $(REPO_ROOT)/tools/ffi_runtime
FLOWC := $(REPO_ROOT)/bin/flowc
BUILD_DIR ?= /tmp/flowcode_c_interop

.PHONY: all test clean

all: $(BUILD_DIR)/host

$(BUILD_DIR)/libflowcode_ffi.so:
	mkdir -p $(BUILD_DIR)
	$(MAKE) -s -C $(FFI_DIR) OUT_DIR=$(BUILD_DIR) all

$(BUILD_DIR)/host: host.c $(BUILD_DIR)/libflowcode_ffi.so
	$(CC) $(CFLAGS) host.c -L$(BUILD_DIR) -Wl,-rpath,$(BUILD_DIR) -lflowcode_ffi -o $(BUILD_DIR)/host

test: $(BUILD_DIR)/host
	FLOW_BIN_DIR=$(REPO_ROOT)/bin $(FLOWC) $(REPO_ROOT)/examples/phase1/01-hello.flow $(BUILD_DIR)/hello.flowc >/dev/null
	FLOW_BIN_DIR=$(REPO_ROOT)/bin $(FLOWC) $(REPO_ROOT)/examples/phase3/01-enum-match.flow $(BUILD_DIR)/enum.flowc >/dev/null
	FLOW_BIN_DIR=$(REPO_ROOT)/bin $(BUILD_DIR)/host $(BUILD_DIR)/hello.flowc | grep -q "FlowCode"
	FLOW_BIN_DIR=$(REPO_ROOT)/bin $(BUILD_DIR)/host $(BUILD_DIR)/enum.flowc | grep -q "27"
	$(CC) $(CFLAGS) -fsanitize=address,undefined host.c $(FFI_DIR)/flowcode_ffi.c -o $(BUILD_DIR)/host_asan
	FLOW_BIN_DIR=$(REPO_ROOT)/bin $(BUILD_DIR)/host_asan $(BUILD_DIR)/hello.flowc | grep -q "FlowCode"
	@echo "INTEROP_C11=PASS"

clean:
	rm -rf $(BUILD_DIR)
