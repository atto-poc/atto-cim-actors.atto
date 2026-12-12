#include "cim.h"
#include <pthread.h>
#include <stdlib.h>
#include <string.h>

#define DIM 256u
#define TILES 4u
#define JOBS 8u
#define CELLS (DIM * DIM)

#ifdef CIM_TEST_GATE
/* Test-only synchronization; never enabled in the production build. */
extern void cim_test_after_row(cim_ticket ticket, size_t row);
#endif

enum job_state { FREE, QUEUED, RUNNING };
struct tile { uint64_t owner, generation; size_t rows, cols; int8_t w[CELLS]; };
struct job { enum job_state state; uint64_t owner, serial; size_t tile, rows, cols; int8_t w[CELLS], x[DIM]; };
struct cim_broker { pthread_mutex_t mu; uint64_t epoch, serial; struct tile tiles[TILES]; struct job jobs[JOBS]; };

static cim_status unlock(cim_broker *b, cim_status s) { pthread_mutex_unlock(&b->mu); return s; }
static struct tile *authorized(cim_broker *b, uint64_t caller, cim_cap cap) {
    if (!caller || cap.epoch != b->epoch || cap.tile >= TILES || cap.owner != caller) return NULL;
    struct tile *t = &b->tiles[cap.tile];
    return t->owner == caller && t->generation == cap.generation ? t : NULL;
}
static struct job *find_job(cim_broker *b, uint64_t caller, cim_ticket ticket) {
    if (!caller || ticket.epoch != b->epoch || !ticket.serial) return NULL;
    for (size_t i = 0; i < JOBS; ++i) {
        struct job *j = &b->jobs[i];
        if (j->state != FREE && j->serial == ticket.serial && j->owner == caller) return j;
    }
    return NULL;
}
cim_broker *cim_create(uint64_t epoch) {
    if (!epoch) return NULL;
    cim_broker *b = calloc(1, sizeof *b);
    if (!b) return NULL;
    if (pthread_mutex_init(&b->mu, NULL)) { free(b); return NULL; }
    b->epoch = epoch;
    return b;
}
cim_status cim_destroy(cim_broker *b) {
    if (!b) return CIM_INVALID;
    pthread_mutex_lock(&b->mu);
    for (size_t i = 0; i < TILES; ++i) if (b->tiles[i].owner) return unlock(b, CIM_BUSY);
    for (size_t i = 0; i < JOBS; ++i) if (b->jobs[i].state != FREE) return unlock(b, CIM_BUSY);
    pthread_mutex_unlock(&b->mu);
    pthread_mutex_destroy(&b->mu);
    free(b);
    return CIM_OK;
}
cim_status cim_allocate(cim_broker *b, uint64_t caller, size_t rows, size_t cols, const int8_t *weights, size_t count, cim_cap *out) {
    if (!b || !caller || !weights || !out || !rows || rows > DIM || !cols || cols > DIM || count != rows * cols) return CIM_INVALID;
    pthread_mutex_lock(&b->mu);
    for (size_t i = 0; i < TILES; ++i) {
        struct tile *t = &b->tiles[i];
        if (t->owner || t->generation == UINT64_MAX) continue;
        ++t->generation;
        t->owner = caller; t->rows = rows; t->cols = cols;
        memcpy(t->w, weights, count);
        *out = (cim_cap){b->epoch, t->generation, caller, i};
        return unlock(b, CIM_OK);
    }
    return unlock(b, CIM_BUSY);
}
cim_status cim_upgrade(cim_broker *b, uint64_t caller, cim_cap cap, const int8_t *weights, size_t count, cim_cap *out) {
    if (!b || !weights || !out) return CIM_INVALID;
    pthread_mutex_lock(&b->mu);
    struct tile *t = authorized(b, caller, cap);
    if (!t) return unlock(b, CIM_DENIED);
    if (count != t->rows * t->cols) return unlock(b, CIM_INVALID);
    if (t->generation == UINT64_MAX) return unlock(b, CIM_EXHAUSTED);
    memcpy(t->w, weights, count);
    ++t->generation;
    *out = (cim_cap){b->epoch, t->generation, caller, cap.tile};
    return unlock(b, CIM_OK);
}
cim_status cim_submit(cim_broker *b, uint64_t caller, cim_cap cap, const int8_t *input, size_t count, cim_ticket *out) {
    if (!b || !input || !out) return CIM_INVALID;
    pthread_mutex_lock(&b->mu);
    struct tile *t = authorized(b, caller, cap);
    if (!t) return unlock(b, CIM_DENIED);
    if (count != t->cols) return unlock(b, CIM_INVALID);
    if (b->serial == UINT64_MAX) return unlock(b, CIM_EXHAUSTED);
    for (size_t i = 0; i < JOBS; ++i) {
        struct job *j = &b->jobs[i];
        if (j->state != FREE) continue;
        j->owner = caller; j->serial = ++b->serial; j->tile = cap.tile;
        j->rows = t->rows; j->cols = t->cols;
        memcpy(j->w, t->w, t->rows * t->cols); memcpy(j->x, input, count);
        j->state = QUEUED;
        *out = (cim_ticket){b->epoch, j->serial};
        return unlock(b, CIM_OK);
    }
    return unlock(b, CIM_BUSY);
}
cim_status cim_execute(cim_broker *b, uint64_t caller, cim_ticket ticket, int32_t *out, size_t count) {
    if (!b || !out) return CIM_INVALID;
    pthread_mutex_lock(&b->mu);
    struct job *j = find_job(b, caller, ticket);
    if (!j) return unlock(b, CIM_DENIED);
    if (j->state != QUEUED) return unlock(b, CIM_BUSY);
    if (count != j->rows) return unlock(b, CIM_INVALID);
    j->state = RUNNING;
    pthread_mutex_unlock(&b->mu);
    /* RUNNING pins this immutable slot; no other API can clear or reuse it. */
    for (size_t r = 0; r < j->rows; ++r) {
        int32_t acc = 0;
        for (size_t c = 0; c < j->cols; ++c) acc += (int32_t)j->w[r * j->cols + c] * j->x[c];
        out[r] = acc;
#ifdef CIM_TEST_GATE
        cim_test_after_row(ticket, r);
#endif
    }
    pthread_mutex_lock(&b->mu);
    memset(j, 0, sizeof *j);
    return unlock(b, CIM_OK);
}
cim_status cim_cancel(cim_broker *b, uint64_t caller, cim_ticket ticket) {
    if (!b) return CIM_INVALID;
    pthread_mutex_lock(&b->mu);
    struct job *j = find_job(b, caller, ticket);
    if (!j) return unlock(b, CIM_DENIED);
    if (j->state != QUEUED) return unlock(b, CIM_BUSY);
    memset(j, 0, sizeof *j);
    return unlock(b, CIM_OK);
}
cim_status cim_release(cim_broker *b, uint64_t caller, cim_cap cap) {
    if (!b) return CIM_INVALID;
    pthread_mutex_lock(&b->mu);
    struct tile *t = authorized(b, caller, cap);
    if (!t) return unlock(b, CIM_DENIED);
    for (size_t i = 0; i < JOBS; ++i) if (b->jobs[i].state != FREE && b->jobs[i].tile == cap.tile) return unlock(b, CIM_BUSY);
    memset(t->w, 0, sizeof t->w);
    t->owner = 0; t->rows = 0; t->cols = 0;
    /* A saturated generation permanently retires the tile. */
    return unlock(b, CIM_OK);
}
