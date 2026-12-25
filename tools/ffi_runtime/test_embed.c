#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "../../doc/ffi-c/flowcode_ffi.h"

static uint8_t *load_file(const char *path, size_t *out_len) {
    FILE *f = fopen(path, "rb");
    if (!f) return NULL;
    fseek(f, 0, SEEK_END);
    long sz = ftell(f);
    fseek(f, 0, SEEK_SET);
    if (sz <= 0) { fclose(f); return NULL; }
    uint8_t *buf = malloc((size_t)sz);
    if (!buf) { fclose(f); return NULL; }
    if (fread(buf, 1, (size_t)sz, f) != (size_t)sz) { free(buf); fclose(f); return NULL; }
    fclose(f);
    *out_len = (size_t)sz;
    return buf;
}

int main(int argc, char **argv) {
    if (argc != 5) {
        fprintf(stderr, "usage: test_embed <hello.flowc> <enum.flowc> <proc.flowc> <worker.flowc>\n");
        return 2;
    }

    /* 1. ABI version check */
    assert(flow_ffi_abi_version() == 2u);
    printf("FFI_ABI_VERSION=OK\n");

    /* 2. Null pointer checks */
    FlowEngineHandle *h = NULL;
    assert(flow_engine_new_from_artifact(NULL, 0, NULL, false, false, false, false, 0, &h) == FLOW_STATUS_NULL_POINTER);
    assert(flow_engine_call_main(NULL, NULL, NULL) == FLOW_STATUS_NULL_POINTER);
    assert(flow_engine_call_fn(NULL, NULL, NULL, 0, NULL, NULL, NULL) == FLOW_STATUS_NULL_POINTER);
    printf("FFI_NULL_CHECKS=OK\n");

    size_t hello_len = 0, enum_len = 0, proc_len = 0, worker_len = 0;
    uint8_t *hello = load_file(argv[1], &hello_len);
    uint8_t *enum_a = load_file(argv[2], &enum_len);
    uint8_t *proc_a = load_file(argv[3], &proc_len);
    uint8_t *worker_a = load_file(argv[4], &worker_len);
    assert(hello && enum_a && proc_a && worker_a);

    /* 3. Invalid UTF-8 project_root */
    assert(flow_engine_new_from_artifact(hello, hello_len, "\xff\xfe", true, false, false, false, 0, &h) == FLOW_STATUS_INVALID_UTF8);
    printf("FFI_INVALID_UTF8=OK\n");

    /* 4. Corrupt magic / checksum */
    uint8_t bad_buf[32];
    memset(bad_buf, 0x41, sizeof(bad_buf));
    assert(flow_engine_new_from_artifact(bad_buf, sizeof(bad_buf), NULL, true, false, false, false, 0, &h) == FLOW_STATUS_DECODE_ERROR);
    uint8_t *flipped = malloc(hello_len);
    memcpy(flipped, hello, hello_len);
    flipped[hello_len - 1] ^= 0x01u;
    assert(flow_engine_new_from_artifact(flipped, hello_len, NULL, true, false, false, false, 0, &h) == FLOW_STATUS_DECODE_ERROR);
    free(flipped);
    printf("FFI_DECODE_ERROR=OK\n");

    /* 5. Default-deny stdout & BIT_PROCESS denial */
    assert(flow_engine_new_from_artifact(hello, hello_len, NULL, false, false, false, false, 0, &h) == FLOW_STATUS_CAPABILITY_DENIED);
    assert(flow_engine_new_from_artifact(proc_a, proc_len, NULL, true, true, true, true, 0, &h) == FLOW_STATUS_CAPABILITY_DENIED);
    printf("FFI_CAP_DENY=OK\n");

    /* 6. Real FLWC v1 execution (hello.flowc compiled by active bin/flowc) */
    assert(flow_engine_new_from_artifact(hello, hello_len, ".", true, true, false, false, 0, &h) == FLOW_STATUS_OK);
    FlowCBuffer out = {0}, err = {0};
    FlowCStatus st = flow_engine_call_main(h, &out, &err);
    if (st != FLOW_STATUS_OK) {
        fprintf(stderr, "hello call_main failed st=%d err=%s\n", (int)st, flow_engine_last_error(h));
        return 1;
    }
    assert(out.ptr && out.len > 0);
    assert(strstr((const char *)out.ptr, "FlowCode") != NULL);
    flow_buffer_free(out);
    flow_buffer_free(err);
    flow_engine_free(h);
    printf("FFI_EXEC_V1=OK\n");

    /* 7. Real FLWC v2 enum/match execution */
    assert(flow_engine_new_from_artifact(enum_a, enum_len, ".", true, true, false, false, 0, &h) == FLOW_STATUS_OK);
    st = flow_engine_call_main(h, &out, &err);
    if (st != FLOW_STATUS_OK) {
        fprintf(stderr, "enum call_main failed st=%d err=%s\n", (int)st, flow_engine_last_error(h));
        return 1;
    }
    assert(out.ptr && strstr((const char *)out.ptr, "27") != NULL);
    flow_buffer_free(out);
    flow_buffer_free(err);
    flow_engine_free(h);
    printf("FFI_EXEC_V2=OK\n");

    /* 8. ABI v2: v1 constructor still rejects BIT_STDIN with -101 */
    assert(flow_engine_new_from_artifact(worker_a, worker_len, ".", true, true, false, false, 0, &h) == FLOW_STATUS_UNSUPPORTED_CAP);

    /* 9. ABI v2: call_fn("main") captures trimmed result */
    FlowCBuffer res = {0};
    assert(flow_engine_new_from_artifact_v2(hello, hello_len, ".", false, true, true, false, false, 0, &h) == FLOW_STATUS_OK);
    st = flow_engine_call_fn(h, "main", NULL, 0, &res, &out, &err);
    assert(st == FLOW_STATUS_OK && res.ptr && strstr((const char *)res.ptr, "FlowCode") != NULL);
    flow_buffer_free(res); flow_buffer_free(out); flow_buffer_free(err);
    /* Named non-main call rejected when allow_stdin == false */
    assert(flow_engine_call_fn(h, "add_task", (const uint8_t *)"{}", 2, &res, &out, &err) == FLOW_STATUS_CAPABILITY_DENIED);
    flow_engine_free(h);

    /* 10. ABI v2: named NDJSON dispatch on real worker.flowc */
    assert(flow_engine_new_from_artifact_v2(worker_a, worker_len, ".", true, true, true, false, false, 0, &h) == FLOW_STATUS_OK);
    st = flow_engine_call_fn(h, "add_task", (const uint8_t *)"{}", 2, &res, &out, &err);
    if (st != FLOW_STATUS_OK) {
        fprintf(stderr, "worker add_task failed st=%d err=%s\n", (int)st, flow_engine_last_error(h));
        return 1;
    }
    assert(res.ptr && strstr((const char *)res.ptr, "\"total\":1") != NULL);
    flow_buffer_free(res); flow_buffer_free(out); flow_buffer_free(err);

    /* Unknown event returns structured error */
    st = flow_engine_call_fn(h, "bogus", (const uint8_t *)"{}", 2, &res, &out, &err);
    assert(st == FLOW_STATUS_RUNTIME_ERROR && strstr(flow_engine_last_error(h), "unknown_event") != NULL);
    flow_buffer_free(res); flow_buffer_free(out); flow_buffer_free(err);

    /* Invalid function name, invalid UTF-8 JSON, and >64 KiB payload checks */
    assert(flow_engine_call_fn(h, "bad-name", NULL, 0, &res, &out, &err) == FLOW_STATUS_DECODE_ERROR);
    assert(flow_engine_call_fn(h, "add_task", (const uint8_t *)"\xff\xfe", 2, &res, &out, &err) == FLOW_STATUS_INVALID_UTF8);
    assert(flow_engine_call_fn(h, "add_task", (const uint8_t *)"{}", 65537u, &res, &out, &err) == FLOW_STATUS_BUDGET_EXCEEDED);
    flow_engine_free(h);
    printf("FFI_V2_CALL_FN=OK\n");

    free(hello);
    free(enum_a);
    free(proc_a);
    free(worker_a);
    printf("FLOWCODE_FFI_EMBED=PASS\n");
    return 0;
}
