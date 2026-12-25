CC ?= gcc
AR ?= ar
CFLAGS ?= -std=c11 -O2 -fPIC -Wall -Wextra -Wpedantic -Werror
ABI_MAJOR := 1
ABI_VERSION := 1.1.0
OUT_DIR ?= build

STATIC_LIB := $(OUT_DIR)/libflowcode_ffi.a
SHARED_LIB_VER := $(OUT_DIR)/libflowcode_ffi.so.$(ABI_VERSION)
SHARED_LIB_SONAME := libflowcode_ffi.so.$(ABI_MAJOR)
SHARED_LIB := $(OUT_DIR)/libflowcode_ffi.so
OBJ := $(OUT_DIR)/flowcode_ffi.o

.PHONY: all clean test

all: $(STATIC_LIB) $(SHARED_LIB)

$(OUT_DIR):
	mkdir -p $(OUT_DIR)

$(OBJ): flowcode_ffi.c ../../doc/ffi-c/flowcode_ffi.h | $(OUT_DIR)
	$(CC) $(CFLAGS) -c flowcode_ffi.c -o $(OBJ)

$(STATIC_LIB): $(OBJ)
	$(AR) rcs $(STATIC_LIB) $(OBJ)

$(SHARED_LIB_VER): $(OBJ)
	$(CC) -shared -Wl,-soname,$(SHARED_LIB_SONAME) -o $(SHARED_LIB_VER) $(OBJ)

$(SHARED_LIB): $(SHARED_LIB_VER)
	ln -sf libflowcode_ffi.so.$(ABI_VERSION) $(OUT_DIR)/$(SHARED_LIB_SONAME)
	ln -sf $(SHARED_LIB_SONAME) $(SHARED_LIB)

test:
	sh ./build_and_test.sh

clean:
	rm -rf $(OUT_DIR)
