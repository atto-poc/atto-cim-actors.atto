#include "cim.h"
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define CHECK(x) do { if (!(x)) { fprintf(stderr, "FAIL line %d: %s\n", __LINE__, #x); abort(); } } while (0)
static pthread_mutex_t gate = PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t changed = PTHREAD_COND_INITIALIZER;
static uint64_t held_serial;
static int entered, resume;

/* The old computation has completed row 0 but cannot touch row 1 until
 * the main thread publishes and executes the replacement generation. */
void cim_test_after_row(cim_ticket ticket, size_t row) {
    CHECK(!pthread_mutex_lock(&gate));
    if (ticket.serial == held_serial && row == 0) {
        entered = 1;
        CHECK(!pthread_cond_broadcast(&changed));
        while (!resume) CHECK(!pthread_cond_wait(&changed, &gate));
    }
    CHECK(!pthread_mutex_unlock(&gate));
}
struct task { cim_broker *b; cim_ticket ticket; int32_t out[2]; cim_status status; };
static void *execute(void *arg) {
    struct task *t = arg;
    t->status = cim_execute(t->b, 1, t->ticket, t->out, 2);
    return NULL;
}
int main(void) {
    cim_broker *b = cim_create(71);
    CHECK(b);
    const int8_t w1[] = {1, 2, -1, 1}, w2[] = {2, 2, 3, -1}, x[] = {3, 4};
    for (unsigned i = 0; i < 64; ++i) {
        cim_cap a, next, other;
        cim_ticket fresh, spare;
        struct task old = {.b = b};
        CHECK(cim_allocate(b, 1, 2, 2, w1, 4, &a) == CIM_OK);
        CHECK(cim_submit(b, 1, a, x, 2, &old.ticket) == CIM_OK);
        CHECK(!pthread_mutex_lock(&gate));
        held_serial = old.ticket.serial; entered = resume = 0;
        CHECK(!pthread_mutex_unlock(&gate));
        pthread_t worker;
        CHECK(!pthread_create(&worker, NULL, execute, &old));
        CHECK(!pthread_mutex_lock(&gate));
        while (!entered) CHECK(!pthread_cond_wait(&changed, &gate));
        CHECK(!pthread_mutex_unlock(&gate));
        int32_t out[2] = {-99, -99};
        CHECK(cim_execute(b, 1, old.ticket, out, 2) == CIM_BUSY);
        CHECK(out[0] == -99 && out[1] == -99);
        CHECK(cim_cancel(b, 1, old.ticket) == CIM_BUSY);
        CHECK(cim_execute(b, 2, old.ticket, out, 2) == CIM_DENIED);
        CHECK(cim_upgrade(b, 1, a, w2, 4, &next) == CIM_OK);
        CHECK(cim_submit(b, 1, a, x, 2, &fresh) == CIM_DENIED);
        CHECK(cim_release(b, 1, next) == CIM_BUSY);
        CHECK(cim_submit(b, 1, next, x, 2, &fresh) == CIM_OK);
        CHECK(cim_execute(b, 1, fresh, out, 2) == CIM_OK);
        CHECK(out[0] == 14 && out[1] == 5);
        CHECK(cim_submit(b, 1, next, x, 2, &spare) == CIM_OK);
        CHECK(cim_cancel(b, 1, spare) == CIM_OK);
        CHECK(cim_release(b, 1, next) == CIM_BUSY);
        CHECK(!pthread_mutex_lock(&gate));
        resume = 1;
        CHECK(!pthread_cond_broadcast(&changed));
        CHECK(!pthread_mutex_unlock(&gate));
        CHECK(!pthread_join(worker, NULL));
        CHECK(old.status == CIM_OK && old.out[0] == 11 && old.out[1] == 1);
        CHECK(cim_execute(b, 1, old.ticket, out, 2) == CIM_DENIED);
        CHECK(cim_release(b, 1, next) == CIM_OK);
        CHECK(cim_allocate(b, 2, 2, 2, w1, 4, &other) == CIM_OK);
        CHECK(other.tile == a.tile && other.generation > next.generation);
        CHECK(cim_submit(b, 1, next, x, 2, &spare) == CIM_DENIED);
        CHECK(cim_release(b, 2, other) == CIM_OK);
    }
    CHECK(cim_destroy(b) == CIM_OK);
    CHECK(!pthread_cond_destroy(&changed));
    CHECK(!pthread_mutex_destroy(&gate));
    puts("CIM_OVERLAP_OK 64 forced mid-computation cutovers; 256 verified outputs");
    return 0;
}
