// SPDX-License-Identifier: Apache-2.0
#pragma once
#include <openssl/crypto.h>
inline void mbedtls_platform_zeroize(void *p, size_t n) { OPENSSL_cleanse(p, n); }
