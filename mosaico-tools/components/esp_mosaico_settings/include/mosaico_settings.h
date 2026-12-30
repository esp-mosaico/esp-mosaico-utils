// SPDX-License-Identifier: Apache-2.0
#pragma once
#include <stddef.h>
#include <stdbool.h>
#include <stdint.h>
#include <string.h>

typedef enum { MOSAICO_KEEP, MOSAICO_ADD, MOSAICO_REPLACE, MOSAICO_CLEAR } mosaico_edit_t;
typedef struct {
    const char *id;
    size_t max_bytes;
    bool sensitive;
    bool (*validate)(const char *value);
} mosaico_field_t;

// Validate under the same application lock as the eventual profile commit.
// Empty inputs preserve existing values. Removal is a separate operation.
static inline bool mosaico_edit_valid(const mosaico_field_t *field, mosaico_edit_t op,
                                      bool present, const char *value)
{
    if (!field || !field->id || !*field->id || !value) return false;
    if (op == MOSAICO_KEEP) return !*value;
    if (op == MOSAICO_CLEAR) return present && !*value;
    if ((present ? MOSAICO_REPLACE : MOSAICO_ADD) != op || !*value ||
        strlen(value) > field->max_bytes) return false;
    return !field->validate || field->validate(value);
}

typedef enum {
    MOSAICO_SAVED, MOSAICO_BUSY, MOSAICO_INVALID, MOSAICO_SAVE_FAILED,
    MOSAICO_APPLY_FAILED, MOSAICO_RESTART_REQUIRED
} mosaico_save_result_t;
typedef struct {
    bool (*busy)(void *ctx);
    bool (*validate)(void *ctx, const void *candidate);
    bool (*store)(void *ctx, const void *candidate);
    bool (*activate)(void *ctx, const void *candidate);
} mosaico_settings_ops_t;

// Caller serializes edits and owns staging, confirmation, durable storage and
// data lifetime. A failed activation must not be reported as a failed write.
static inline mosaico_save_result_t mosaico_settings_commit(
    const mosaico_settings_ops_t *ops, void *ctx, const void *candidate, bool restart)
{
    if (!candidate || !ops || !ops->store || !ops->validate || (!restart && !ops->activate))
        return MOSAICO_INVALID;
    if (ops->busy && ops->busy(ctx)) return MOSAICO_BUSY;
    if (!ops->validate(ctx, candidate)) return MOSAICO_INVALID;
    if (!ops->store(ctx, candidate)) return MOSAICO_SAVE_FAILED;
    if (restart) return MOSAICO_RESTART_REQUIRED;
    return ops->activate(ctx, candidate) ? MOSAICO_SAVED : MOSAICO_APPLY_FAILED;
}
