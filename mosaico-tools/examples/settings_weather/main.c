// SPDX-License-Identifier: Apache-2.0
// Host-only example. Synthetic data, no network or SDK required.
#include "mosaico_settings.h"
#include <assert.h>
#include <stdio.h>

typedef struct { char city[33], token[65]; } weather_profile_t;
typedef struct {
    weather_profile_t stored, active;
    bool busy, fail_store, fail_apply;
} weather_t;

static const mosaico_field_t city = {"city", 32, false, NULL};
static const mosaico_field_t token = {"weather_token", 64, true, NULL};
static bool busy(void *ctx) { return ((weather_t *)ctx)->busy; }
static bool validate(void *ctx, const void *candidate) {
    (void)ctx;
    const weather_profile_t *p = candidate;
    return p->city[0] && memchr(p->city, 0, sizeof p->city) && memchr(p->token, 0, sizeof p->token);
}
static bool store(void *ctx, const void *candidate) {
    weather_t *w = ctx;
    if (w->fail_store) return false;
    w->stored = *(const weather_profile_t *)candidate;
    return true;
}
static bool activate(void *ctx, const void *candidate) {
    weather_t *w = ctx;
    if (w->fail_apply) return false;
    w->active = *(const weather_profile_t *)candidate;
    return true;
}
int main(void) {
    weather_t w = {0};
    const mosaico_settings_ops_t ops = {busy, validate, store, activate};
    weather_profile_t draft = {"Shanghai", "synthetic"};
    assert(mosaico_edit_valid(&city, MOSAICO_ADD, false, draft.city));
    assert(mosaico_edit_valid(&token, MOSAICO_ADD, false, draft.token));
    assert(!mosaico_edit_valid(&token, MOSAICO_REPLACE, false, draft.token));
    assert(mosaico_settings_commit(&ops, &w, &draft, false) == MOSAICO_SAVED);
    assert(!mosaico_edit_valid(&token, MOSAICO_ADD, true, "other"));
    assert(mosaico_edit_valid(&token, MOSAICO_KEEP, true, ""));
    assert(mosaico_edit_valid(&token, MOSAICO_REPLACE, true, "new"));
    strcpy(draft.token, "new");
    w.busy = true;
    assert(mosaico_settings_commit(&ops, &w, &draft, false) == MOSAICO_BUSY);
    w.busy = false;
    w.fail_store = true;
    assert(mosaico_settings_commit(&ops, &w, &draft, false) == MOSAICO_SAVE_FAILED);
    assert(!strcmp(w.stored.token, "synthetic"));
    w.fail_store = false;
    w.fail_apply = true;
    assert(mosaico_settings_commit(&ops, &w, &draft, false) == MOSAICO_APPLY_FAILED);
    assert(!strcmp(w.stored.token, "new") && !strcmp(w.active.token, "synthetic"));
    w.fail_apply = false;
    assert(mosaico_edit_valid(&token, MOSAICO_CLEAR, true, ""));
    memset(draft.token, 0, sizeof draft.token);
    assert(mosaico_settings_commit(&ops, &w, &draft, false) == MOSAICO_SAVED);
    assert(!w.active.token[0] && !strcmp(w.active.city, "Shanghai"));
    puts("Weather settings passed");
}
