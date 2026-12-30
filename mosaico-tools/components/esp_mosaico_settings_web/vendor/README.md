# Offline LAN form dependency

`lan.min.js` is generated from `seal.js` and the AES-GCM export of
`@noble/ciphers` 2.5.0. See `noble-ciphers.LICENSE`, embedded by page.cmake.
No runtime CDN, node installation or network download is required.

To regenerate, copy seal.js to a temporary directory and run there

```sh
npm install --ignore-scripts --save-exact @noble/ciphers@2.5.0 esbuild@0.27.3
./node_modules/.bin/esbuild seal.js --bundle --global-name=MosaicoLan --platform=browser --target=es2020 --minify --outfile=lan.min.js
```

Copy the generated file and the dependency's LICENSE back here. Keep the
license filename above and review the browser and device round-trip tests.
