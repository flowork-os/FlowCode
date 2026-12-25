#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "../../../doc/ffi-c/flowcode_ffi.h"

static uint8_t *read_artifact(const char *path, size_t *out_len) {
    FILE *f = fopen(path, "rb");
    if (!f) {
        return NULL;
    }
    if (fseek(f, 0, SEEK_END) != 0) {
        fclose(f);
        return NULL;
    }
    long sz = ftell(f);
    if (sz <= 0 || fseek(f, 0, SEEK_SET) != 0) {
        fclose(f);
        return NULL;
    }
    uint8_t *buf = (uint8_t *)malloc((size_t)sz);
    if (!buf) {
        fclose(f);
        return NULL;
    }
    if (fread(buf, 1, (size_t)sz, f) != (size_t)sz) {
        free(buf);
        fclose(f);
        return NULL;
    }
    fclose(f);
    *out_len = (size_t)sz;
    return buf;
}

int main(int argc, char **argv) {
    if (argc < 2) {
        fprintf(stderr, "usage: %s <module.flowc> [--allow-fs]\n", argv[0]);
        return 2;
    }

    bool allow_fs = (argc >= 3 && strcmp(argv[2], "--allow-fs") == 0);
    size_t len = 0;
    uint8_t *bytes = read_artifact(argv[1], &len);
    if (!bytes) {
        fprintf(stderr, "error: failed to read artifact %s\n", argv[1]);
        return 1;
    }

    printf("abi=%u\n", flow_ffi_abi_version());

    FlowEngineHandle *engine = NULL;
    FlowCStatus st = flow_engine_new_from_artifact(
        bytes,
        len,
        ".",
        true,      /* allow_stdout */
        true,      /* allow_stderr */
        false,     /* allow_clock */
        allow_fs,  /* allow_filesystem */
        0,         /* default step_budget (1_000_000) */
        &engine
    );
    free(bytes);

    if (st != FLOW_STATUS_OK) {
        fprintf(stderr, "error: flow_engine_new_from_artifact failed (status=%d)\n", (int)st);
        return 1;
    }

    FlowCBuffer out = {0};
    FlowCBuffer err = {0};
    st = flow_engine_call_main(engine, &out, &err);
    if (st != FLOW_STATUS_OK) {
        const char *msg = flow_engine_last_error(engine);
        fprintf(stderr, "error: call_main failed (status=%d): %s\n", (int)st, msg ? msg : "");
        flow_buffer_free(out);
        flow_buffer_free(err);
        flow_engine_free(engine);
        return 1;
    }

    if (out.ptr && out.len > 0) {
        fwrite(out.ptr, 1, out.len, stdout);
    }
    if (err.ptr && err.len > 0) {
        fwrite(err.ptr, 1, err.len, stderr);
    }

    flow_buffer_free(out);
    flow_buffer_free(err);
    flow_engine_free(engine);
    return 0;
}
