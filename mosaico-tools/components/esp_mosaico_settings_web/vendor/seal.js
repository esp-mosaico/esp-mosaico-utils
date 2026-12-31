// SPDX-License-Identifier: Apache-2.0
// Embedded locally for phones where HTTP origins lack SubtleCrypto.
import { gcm } from '@noble/ciphers/aes.js';
import { hexToBytes, concatBytes } from '@noble/ciphers/utils.js';

export function seal(keyHex, ticket, text) {
  const nonce = crypto.getRandomValues(new Uint8Array(12));
  const utf8 = new TextEncoder();
  const key = hexToBytes(keyHex);
  const data = utf8.encode(text);
  try {
    const cipher = gcm(key, nonce, utf8.encode(ticket));
    return concatBytes(nonce, cipher.encrypt(data));
  } finally {
    key.fill(0);
    data.fill(0);
  }
}
