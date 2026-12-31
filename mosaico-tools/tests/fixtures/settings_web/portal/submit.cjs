// SPDX-License-Identifier: Apache-2.0
// Feed the offline browser bundle's envelopes to the real Portal handler.
const {spawn} = require('node:child_process');
const {webcrypto} = require('node:crypto');
const {readFileSync} = require('node:fs');
const {createInterface} = require('node:readline');
const {runInNewContext} = require('node:vm');

const [, , bundle, exe] = process.argv;
const seal = runInNewContext(readFileSync(bundle, 'utf8') + ';MosaicoLan.seal', {
  crypto: {getRandomValues: bytes => webcrypto.getRandomValues(bytes)}, TextEncoder,
});
const ticket = '0123456789abcdef0123456789abcdef';
const peer = spawn(exe, [], {stdio: ['pipe', 'pipe', 'inherit'], timeout: 10000});
const lines = createInterface({input: peer.stdout});
lines.once('line', key => {
  const packets = [
    seal(key, ticket, 'save\napi_key=sk-live-demo'),
    seal(key, 'fedcba9876543210fedcba9876543210', 'save\nx'),
    seal(key, ticket, 'wipe\nall'),
    seal(key, ticket, 'save\n' + 'x'.repeat(1800)),
  ];
  peer.stdin.end(packets.map(packet => Buffer.from(packet).toString('hex')).join('\n') + '\n');
});
peer.on('close', code => { process.exitCode = code ?? 1; });
