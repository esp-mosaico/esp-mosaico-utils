// SPDX-License-Identifier: Apache-2.0
#pragma once
#include <cstddef>
#include <cstdint>
#include <cstring>
#include <openssl/evp.h>
#include <openssl/rand.h>

using psa_status_t = int;
using psa_key_id_t = int;
constexpr psa_status_t PSA_SUCCESS = 0;
constexpr psa_status_t PSA_ERROR_INVALID_SIGNATURE = -149;
constexpr int PSA_KEY_TYPE_AES = 1;
constexpr int PSA_ALG_GCM = 2;
constexpr int PSA_KEY_USAGE_DECRYPT = 3;

struct psa_key_attributes_t { int type; size_t bits; int alg; int usage; };
#define PSA_KEY_ATTRIBUTES_INIT {0, 0, 0, 0}
inline void psa_set_key_type(psa_key_attributes_t *a, int t) { a->type = t; }
inline void psa_set_key_bits(psa_key_attributes_t *a, size_t b) { a->bits = b; }
inline void psa_set_key_algorithm(psa_key_attributes_t *a, int alg) { a->alg = alg; }
inline void psa_set_key_usage_flags(psa_key_attributes_t *a, int u) { a->usage = u; }
inline void psa_reset_key_attributes(psa_key_attributes_t *a) { *a = {}; }
inline psa_status_t psa_crypto_init() { return PSA_SUCCESS; }
inline psa_status_t psa_generate_random(uint8_t *out, size_t n) {
  return RAND_bytes(out, static_cast<int>(n)) == 1 ? PSA_SUCCESS : -1;
}

inline uint8_t g_key_slot[16]{};
inline bool g_key_live = false;
inline psa_status_t psa_import_key(const psa_key_attributes_t *a, const uint8_t *k,
                                   size_t n, psa_key_id_t *id) {
  if (a->bits != 128 || n != 16 || g_key_live) return -1;
  memcpy(g_key_slot, k, 16);
  g_key_live = true;
  *id = 7;
  return PSA_SUCCESS;
}
inline psa_status_t psa_destroy_key(psa_key_id_t id) {
  if (id != 7 || !g_key_live) return -1;
  OPENSSL_cleanse(g_key_slot, sizeof g_key_slot);
  g_key_live = false;
  return PSA_SUCCESS;
}
inline psa_status_t psa_aead_decrypt(psa_key_id_t id, int, const uint8_t *nonce, size_t nonce_len,
                                     const uint8_t *aad, size_t aad_len, const uint8_t *ct,
                                     size_t ct_len, uint8_t *out, size_t out_size, size_t *out_len) {
  if (id != 7 || !g_key_live || nonce_len != 12 || ct_len < 16 || ct_len - 16 > out_size)
    return -1;
  EVP_CIPHER_CTX *ctx = EVP_CIPHER_CTX_new();
  int len = 0, tail = 0;
  const size_t body_len = ct_len - 16;
  bool ok = ctx &&
            EVP_DecryptInit_ex(ctx, EVP_aes_128_gcm(), nullptr, nullptr, nullptr) == 1 &&
            EVP_CIPHER_CTX_ctrl(ctx, EVP_CTRL_GCM_SET_IVLEN, 12, nullptr) == 1 &&
            EVP_DecryptInit_ex(ctx, nullptr, nullptr, g_key_slot, nonce) == 1 &&
            EVP_DecryptUpdate(ctx, nullptr, &len, aad, static_cast<int>(aad_len)) == 1 &&
            EVP_DecryptUpdate(ctx, out, &len, ct, static_cast<int>(body_len)) == 1 &&
            EVP_CIPHER_CTX_ctrl(ctx, EVP_CTRL_GCM_SET_TAG, 16,
                                const_cast<uint8_t *>(ct + body_len)) == 1 &&
            EVP_DecryptFinal_ex(ctx, out + len, &tail) == 1;
  if (ctx) EVP_CIPHER_CTX_free(ctx);
  if (!ok) return PSA_ERROR_INVALID_SIGNATURE;
  *out_len = static_cast<size_t>(len + tail);
  return PSA_SUCCESS;
}
