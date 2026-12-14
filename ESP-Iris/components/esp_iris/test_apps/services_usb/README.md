# ESP-Iris M6-M9 USB service board test

This internal 2 MB application is an application-only flashing fixture for the
Mosaico High-Speed CDC0 link. It registers deterministic service data:

- binary RPC service 1, method 1 echoes its request body;
- a pull screenshot backend returns a 2×2 RGB565 image;
- IMAGE streaming submits a four-byte synthetic JPEG while enabled;
- a wear-levelled FATFS partition is exported as the `fs` logical volume for
  upload, download, directory creation, rename and delete tests.

The fixture uses a custom 2 MB partition table and must be written with a full
`flash`, not `app-flash`. The `storage` partition can be formatted when first
mounted. FATFS does not provide atomic replacement semantics, so the fixture
intentionally does not advertise `ATOMIC_REPLACE`; create-only uploads are
still fully supported. Restore the minimal/product application and its
partition table after the service test.

Hardware file-service end-to-end checks run through the Gateway v2 E2E suite in
[the E2E tests](../../tools/tests/e2e/README.md) (`test_30_services.py`).
