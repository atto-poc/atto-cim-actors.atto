#include "cim.h"
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#define CHECK(x) do { if (!(x)) { fprintf(stderr, "FAIL line %d: %s\n", __LINE__, #x); abort(); } } while (0)
struct work { cim_broker *b; cim_ticket ticket; int32_t result[256]; cim_status status; };
static void *run(void *arg) {
    struct work *w = arg;
    w->status = cim_execute(w->b, 1, w->ticket, w->result, 256);
    return NULL;
}
int main(void) {
    cim_broker *b = cim_create(1), *other = cim_create(2);
    CHECK(b && other && !cim_create(0));
    int8_t w[256 * 256], x[256];
    memset(w, 1, sizeof w); memset(x, 3, sizeof x);
    cim_cap a, next, foreign;
    CHECK(cim_allocate(b, 1, 256, 256, w, sizeof w, &a) == CIM_OK);
    CHECK(cim_allocate(other, 1, 256, 256, w, sizeof w, &foreign) == CIM_OK);
    cim_ticket ticket, pending[8];
    CHECK(cim_submit(other, 1, a, x, sizeof x, &ticket) == CIM_DENIED);
    CHECK(cim_submit(b, 2, a, x, sizeof x, &ticket) == CIM_DENIED);
    CHECK(cim_submit(b, 1, a, x, 255, &ticket) == CIM_INVALID);
    CHECK(cim_destroy(b) == CIM_BUSY);
    for (size_t i = 0; i < 8; ++i) CHECK(cim_submit(b, 1, a, x, sizeof x, &pending[i]) == CIM_OK);
    CHECK(cim_submit(b, 1, a, x, sizeof x, &ticket) == CIM_BUSY);
    CHECK(cim_release(b, 1, a) == CIM_BUSY);
    CHECK(cim_cancel(b, 2, pending[0]) == CIM_DENIED);
    CHECK(cim_execute(other, 1, pending[0], (int32_t[256]){0}, 256) == CIM_DENIED);
    CHECK(cim_execute(b, 1, pending[0], (int32_t[256]){0}, 255) == CIM_INVALID);
    for (size_t i = 0; i < 8; ++i) CHECK(cim_cancel(b, 1, pending[i]) == CIM_OK);
    CHECK(cim_cancel(b, 1, pending[0]) == CIM_DENIED);
    for (int i = 0; i < 128; ++i) {
        struct work old = {.b = b}, duplicate = {.b = b};
        CHECK(cim_submit(b, 1, a, x, sizeof x, &old.ticket) == CIM_OK);
        duplicate.ticket = old.ticket;
        pthread_t p, q;
        CHECK(!pthread_create(&p, NULL, run, &old));
        CHECK(!pthread_create(&q, NULL, run, &duplicate));
        int prior = w[0];
        memset(w, prior == 1 ? 2 : 1, sizeof w);
        CHECK(cim_upgrade(b, 1, a, w, sizeof w, &next) == CIM_OK);
        CHECK(cim_submit(b, 1, a, x, sizeof x, &ticket) == CIM_DENIED);
        a = next;
        CHECK(!pthread_join(p, NULL) && !pthread_join(q, NULL));
        CHECK((old.status == CIM_OK) != (duplicate.status == CIM_OK));
        struct work *winner = old.status == CIM_OK ? &old : &duplicate;
        for (size_t k = 0; k < 256; ++k) CHECK(winner->result[k] == prior * 3 * 256);
        CHECK(cim_cancel(b, 1, old.ticket) == CIM_DENIED);
    }
    for (size_t i = 0; i < sizeof w; ++i) w[i] = -128;
    for (size_t i = 0; i < sizeof x; ++i) x[i] = -128;
    CHECK(cim_upgrade(b, 1, a, w, sizeof w, &next) == CIM_OK);
    CHECK(cim_submit(b, 1, next, x, sizeof x, &ticket) == CIM_OK);
    int32_t result[256];
    CHECK(cim_execute(b, 1, ticket, result, 256) == CIM_OK);
    for (size_t k = 0; k < 256; ++k) CHECK(result[k] == 4194304);
    CHECK(cim_release(b, 1, next) == CIM_OK);
    CHECK(cim_allocate(b, 2, 1, 1, w, 1, &a) == CIM_OK);
    CHECK(cim_submit(b, 1, next, x, 1, &ticket) == CIM_DENIED);
    CHECK(cim_release(b, 2, a) == CIM_OK);
    CHECK(cim_release(other, 1, foreign) == CIM_OK);
    CHECK(cim_destroy(b) == CIM_OK && cim_destroy(other) == CIM_OK);
    puts("CIM_NATIVE_OK 128 upgrade/duplicate races; 32768 checked snapshot outputs");
    return 0;
}
