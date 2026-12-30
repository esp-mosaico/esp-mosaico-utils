// SPDX-License-Identifier: Apache-2.0
#include "mosaico_lan_key.hpp"
#include "mbedtls/platform_util.h"
#include "psa/crypto.h"
#include <cstring>

namespace mosaico_web {
LanKey::~LanKey() {
  mbedtls_platform_zeroize(key, sizeof key);
}

bool LanKey::generate(char (&hex)[33]) {
  if (ready || psa_crypto_init() != PSA_SUCCESS ||
      psa_generate_random(key, sizeof key) != PSA_SUCCESS) return false;
  constexpr char digits[] = "0123456789abcdef";
  for (size_t i = 0; i < sizeof key; ++i) {
    hex[2*i] = digits[key[i] >> 4];
    hex[2*i+1] = digits[key[i] & 15];
  }
  hex[32] = 0;
  ready = true;
  return true;
}

bool LanKey::decrypt(const char (&ticket)[33], const uint8_t *packet, size_t size,
                     char *out, size_t out_capacity) const {
  constexpr size_t nonce = 12;
  if (!out || out_capacity < 2 || out_capacity > max_body_limit + 1) return false;
  if (!ready || !packet || size <= overhead || size - overhead >= out_capacity) {
    mbedtls_platform_zeroize(out, out_capacity);
    return false;
  }
  psa_key_attributes_t attrs = PSA_KEY_ATTRIBUTES_INIT;
  psa_set_key_type(&attrs, PSA_KEY_TYPE_AES);
  psa_set_key_bits(&attrs, 128);
  psa_set_key_algorithm(&attrs, PSA_ALG_GCM);
  psa_set_key_usage_flags(&attrs, PSA_KEY_USAGE_DECRYPT);
  psa_key_id_t id = 0;
  const auto imported = psa_import_key(&attrs, key, sizeof key, &id);
  psa_reset_key_attributes(&attrs);
  if (imported != PSA_SUCCESS) {
    mbedtls_platform_zeroize(out, out_capacity);
    return false;
  }
  size_t n = 0;
  const auto status = psa_aead_decrypt(id, PSA_ALG_GCM, packet, nonce,
      reinterpret_cast<const uint8_t *>(ticket), 32, packet + nonce, size - nonce,
      reinterpret_cast<uint8_t *>(out), out_capacity, &n);
  const auto destroyed = psa_destroy_key(id);
  if (status != PSA_SUCCESS || destroyed != PSA_SUCCESS || n != size - overhead ||
      memchr(out, 0, n)) {
    mbedtls_platform_zeroize(out, out_capacity);
    return false;
  }
  out[n] = 0;
  return true;
}
}
