# GSP host tools

This module uses `esp-gsp-tools` to download and cache GSPC and the simulator.
Callers select the releases. Applications use the ESP-GSP `.gspc_version` convention and
`mosaico-tools/gsp-toolchain.json` for the simulator.
Vibe Mode firmware does not use GSP or this compiler bootstrap.

## Minimal usage

From the utils root:

```sh
python shared/gsp/fetch.py --tool-version "$(cat mosaico-tools/.gspc_version)"
python shared/gsp/fetch.py --toolchain mosaico-tools/gsp-toolchain.json --sim
```

For an ESP-IDF project with a `.gspc_version` file, load it before the IDF project entry point.

```cmake
file(STRINGS "${CMAKE_SOURCE_DIR}/.gspc_version" MOSAICO_GSPC_VERSION LIMIT_COUNT 1)
include("${MOSAICO_UTILS_ROOT}/shared/gsp/compiler.cmake")
```

Alternatively supply `MOSAICO_GSP_TOOLCHAIN`, a path to JSON containing a `gspc`
version string. An explicit version takes precedence. The shared
entry has no default version. `MOSAICO_GSPC_PYTHON` selects the interpreter.
Applications retain their small tools-owned CMake entry to select their pins.

## Contract

- `resolve_release(product=..., version=..., env_var=..., cache_dir=None)`
  returns a borrowed `Path` to a cached executable. Products are `gspc` and `sim`;
  callers select the matching override variable (`GSPC_EXECUTABLE` or
  `GSP_SIM_EXECUTABLE`). Versions are release strings.
- Explicit executable overrides must point to existing files by absolute path.
  They work offline without installing the manager. CMake also accepts an
  explicit compiler without a version pin.
- The manager verifies downloads and maintains versioned caches. If needed,
  the resolver installs `esp-gsp-tools==0.1.*` into an
  isolated environment using Python 3.10 or newer. Existing installations are
  reused. Installation failures are reported.
- Cache precedence is explicit `cache_dir`/`--output-dir`, then
  `GSP_TOOLS_CACHE_DIR`, then legacy `GSPC_CACHE_DIR` or `GSP_SIM_CACHE_DIR`.
  `cache_dir`/`--output-dir` and the legacy per-product variables use an
  `esp-gsp-tools/` subdirectory under the supplied root, keeping legacy
  executables intact alongside the new product, version and platform directories.
- CMake retains explicit executable overrides and refreshes its own selection
  when the version changes. Legacy unknown cache paths may require clearing
  `GSPC_EXECUTABLE` from the build cache.
- CLI success prints only the executable path. Errors exit nonzero.

Application-side component discovery and the simulator runner stay in tools.
They delegate acquisition here and keep their own fallback version policy.
