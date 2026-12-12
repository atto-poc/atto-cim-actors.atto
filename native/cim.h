#ifndef ATTO_CIM_H
#define ATTO_CIM_H
#include <stddef.h>
#include <stdint.h>

typedef struct cim_broker cim_broker;
typedef struct { uint64_t epoch, generation, owner; size_t tile; } cim_cap;
typedef struct { uint64_t epoch, serial; } cim_ticket;
typedef enum { CIM_OK, CIM_INVALID, CIM_DENIED, CIM_BUSY, CIM_EXHAUSTED } cim_status;
/* Epoch must be nonzero and unique across broker lifetimes. Caller IDs are
 * supplied by a trusted runtime; caller buffers must remain valid for the call.
 * Destroy requires external quiescence (no concurrent API entry). */
cim_broker *cim_create(uint64_t epoch);
cim_status cim_destroy(cim_broker *b);
cim_status cim_allocate(cim_broker *b, uint64_t caller, size_t rows, size_t cols, const int8_t *weights, size_t count, cim_cap *out);
cim_status cim_upgrade(cim_broker *b, uint64_t caller, cim_cap cap, const int8_t *weights, size_t count, cim_cap *out);
cim_status cim_submit(cim_broker *b, uint64_t caller, cim_cap cap, const int8_t *input, size_t count, cim_ticket *out);
cim_status cim_execute(cim_broker *b, uint64_t caller, cim_ticket ticket, int32_t *out, size_t count);
cim_status cim_cancel(cim_broker *b, uint64_t caller, cim_ticket ticket);
cim_status cim_release(cim_broker *b, uint64_t caller, cim_cap cap);
#endif
