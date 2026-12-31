#!/usr/bin/env python3
"""Trusted-LAN rehearsal with the real phone page and a synthetic device."""
import argparse
import ctypes as ct
from ctypes.util import find_library
import http.client
import os
from http.server import BaseHTTPRequestHandler, HTTPServer
from ipaddress import IPv4Address
from pathlib import Path
from types import SimpleNamespace
import secrets
import select
import sys
import subprocess
import tempfile
import threading
import time

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

HERE = Path(__file__).resolve().parent
WEB = HERE.parents[1] / "components/esp_mosaico_settings_web"


def clock():
    return time.monotonic_ns() // 1000


def build(directory):
    page = directory / "setup.html"
    subprocess.run(["cmake", f"-DPROFILE={HERE / 'profile.js'}", f"-DOUTPUT={page}",
                    "-P", WEB / "page.cmake"], check=True)
    library = directory / "device.so"
    subprocess.run(["c++", "-std=c++17", "-Wall", "-Wextra", "-Werror", "-fPIC", "-shared",
                    "-I", WEB / "include", HERE / "host.cpp", "-o", library], check=True)
    lib = ct.CDLL(str(library))
    for fn, args, result in (
        (lib.begin, [ct.c_char_p, ct.c_int64], None),
        (lib.request, [ct.c_char_p, ct.c_char_p, ct.c_int64], ct.c_char_p),
        (lib.pending, [ct.c_int64], ct.c_int), (lib.cancel, [], None),
        (lib.decide, [ct.c_bool, ct.c_int64], ct.c_bool),
    ):
        fn.argtypes, fn.restype = args, result
    return lib, page.read_bytes()


def qr(url):
    class Code(ct.Structure):
        _fields_ = [("version", ct.c_int), ("width", ct.c_int), ("data", ct.POINTER(ct.c_ubyte))]

    library = find_library("qrencode")
    if not library:
        raise RuntimeError("Install libqrencode for terminal QR display")
    lib = ct.CDLL(library)
    lib.QRcode_encodeString8bit.restype = ct.POINTER(Code)
    code = lib.QRcode_encodeString8bit(url.encode(), 0, 0)
    if not code:
        raise RuntimeError("QR generation failed")
    try:
        size = code.contents.width
        return "\n".join("".join("  " if 0 <= x < size and 0 <= y < size and
                                 code.contents.data[y * size + x] & 1 else "██"
                                 for x in range(-4, size + 4)) for y in range(-4, size + 4))
    finally:
        lib.QRcode_free(code)


class Phone(BaseHTTPRequestHandler):
    def setup(self):
        super().setup()
        self.connection.settimeout(2)

    def log_message(self, *args):
        pass

    def reply(self, data, content_type="text/plain"):
        self.send_response(200 if data else 403)
        self.send_header("Content-Type", content_type + "; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data or b"invalid")

    def do_GET(self):
        self.reply(self.server.page if self.path == "/" else None, "text/html")

    def do_POST(self):
        s = self.server
        try:
            n = int(self.headers.get("Content-Length", "0"))
            if self.path != "/session" or not 28 < n <= 540 or self.headers.get("X-Mosaico-Session") != s.ticket:
                return self.reply(None)
        except ValueError:
            return self.reply(None)
        self.reply(deliver(s, self.rfile.read(n)))


def deliver(s, packet):
    try:
        body = s.cipher.decrypt(packet[:12], packet[12:], s.ticket.encode())
    except (ValueError, InvalidTag):
        return None
    with s.lock:
        return None if b"\0" in body else s.device.request(s.ticket.encode(), body, clock())


def exercise(server):
    # Simulate the phone using the same offline JS bundle as the generated page.
    script = """
const crypto = require('node:crypto').webcrypto;
const seal = require('node:vm').runInNewContext(require('fs').readFileSync(0,'utf8')
  + ';MosaicoLan.seal', {crypto, TextEncoder});
for (const cmd of ['status','save\\ndemo-1234','status','status'])
  console.log(Buffer.from(seal(process.env.KEY,process.env.TICKET,cmd)).toString('hex'));
"""
    output = subprocess.check_output(["node", "-e", script], input=(WEB / "vendor/lan.min.js").read_bytes(),
                                     env=dict(os.environ, KEY=server.demo_key.hex(), TICKET=server.ticket), timeout=10)
    packets = output.splitlines()
    if len(packets) != 4:
        raise RuntimeError("Missing phone responses")
    for i, expected in enumerate([b"empty", b"pending", b"pending", b"saved"]):
        if i == 3:
            with server.lock:
                if not server.device.decide(True, clock()):
                    raise RuntimeError("Confirmation failed")
        packet = bytes.fromhex(packets[i].decode())
        if server.server_address is None:
            if deliver(server, packet) != expected:
                raise RuntimeError("Unexpected enrollment state")
            continue
        client = http.client.HTTPConnection(*server.server_address, timeout=3)
        try:
            client.request("POST", "/session", packet, {"X-Mosaico-Session": server.ticket})
            if client.getresponse().read() != expected:
                raise RuntimeError("Unexpected enrollment state")
        finally:
            client.close()
    print("PASS sealed phone submission, pending, local confirmation and receipt")


def initialize(server, device, page):
    server.lock = threading.Lock()
    server.device, server.page = device, page
    server.ticket, server.demo_key = secrets.token_hex(16), secrets.token_bytes(16)
    server.cipher = AESGCM(server.demo_key)
    device.begin(server.ticket.encode(), clock())


def serve(directory, address, self_test):
    device, page = build(directory)
    try:
        server = HTTPServer((address, 0), Phone)
    except PermissionError:
        if not self_test:
            raise
        print("Loopback unavailable: checking in-memory submission only, HTTP unverified")
        local = SimpleNamespace(server_address=None)
        initialize(local, device, page)
        try:
            exercise(local)
        finally:
            device.cancel()
        return
    with server as s:
        initialize(s, device, page)
        s.timeout = 0.25
        if self_test:
            # The phone and device run independently; approval is never an HTTP action.
            thread = threading.Thread(target=s.serve_forever, daemon=True)
            thread.start()
            try:
                exercise(s)
            finally:
                s.shutdown()
                thread.join()
                device.cancel()
            return
        url = f"http://{address}:{s.server_port}/#{s.ticket}.{s.demo_key.hex()}"
        print("Synthetic demo only. Scan locally on trusted Wi-Fi. Enter demo-1234 only.")
        print(qr(url))
        until = clock() + 120000000
        prompted = False
        try:
            while clock() < until:
                s.handle_request()
                if device.pending(clock()):
                    if not prompted:
                        print("Mosaico-D00D: save synthetic key? [y/N]", flush=True)
                        prompted = True
                    if not select.select([sys.stdin], [], [], 0)[0]:
                        continue
                    accepted = sys.stdin.readline().strip() == "y"
                    print("Saved" if device.decide(accepted, clock()) else "Not saved")
                    until = min(until, clock() + 5000000)
        finally:
            device.cancel()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    choice = parser.add_mutually_exclusive_group(required=True)
    choice.add_argument("--self-test", action="store_true")
    choice.add_argument("--trusted-lan", type=IPv4Address, help="Explicit private IPv4 of this computer")
    args = parser.parse_args()
    if args.trusted_lan and (not args.trusted_lan.is_private or args.trusted_lan.is_unspecified):
        parser.error("Use a specific private LAN interface")
    with tempfile.TemporaryDirectory() as tmp:
        serve(Path(tmp), str(args.trusted_lan or "127.0.0.1"), args.self_test)
