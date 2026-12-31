# ESP-Mosaico Tools

Workspace command-line tools (`mosaico.py`), project/game templates, build
integration, device operations, and release utilities for ESP-Mosaico
development.

A consuming firmware workspace pins the containing `esp-mosaico-utils`
repository and invokes its own root `mosaico.py` launcher without installing the
package globally. Python 3.10 or newer is required. Shared GSP acquisition
and Ideas display-resource generation live in [shared/](../shared/README.md).

## Terminology and 0.2 baseline

- **Vibe Mode** (`firmware_mode=recovery`): the user-facing retained
  maintenance firmware running ESP-Iris (enter with `iris test enter-recovery`).
- **ROM Download Mode**: the chip-level bootloader download program without
  ESP-Iris (`recover` flashes base firmware here).
- **0.2 compatibility boundary**: uses Gateway API 2, Iris wire version 2,
  Recovery ABI 2, and the `mosaico-retained-test-2m-v2` product contract.
  The source checkout includes no generated firmware images; `mosaico.py
  recover` fetches and verifies reviewed Recovery bundles automatically from
  the public multi-source Recovery API and caches them locally on demand (you
  can also browse published versions or download bundles manually from the
  [Vibe Mode release page](https://vibe-mode.mosaico.esp-claw.com/)). Older 0.1
  devices and bundles require a separate 0.1 environment. See the
  [0.2 software specification](docs/mosaico-tools-software-spec.md) and
  [0.2 migration guide](docs/migration-0.2.md).

## Documentation

| Document | Scope |
| --- | --- |
| [Application integration](docs/application-integration.md) | Templates, CMake integration, GSP/Raylib builds, System Update, and `iris flash` / `app-flash` |
| [Device operations](docs/device-operations.md) | Gateway sessions, device selection, TCP pairing, takeover, updates, UART `run-app`, and diagnostics |
| [Base firmware recovery](docs/recovery.md) | `recover`, multi-source API cache, local bundle overrides, `--source current`, and `--hardware-mac` |
| [Project template format](docs/project-template.md) | Schema v1 template descriptions, path anchors, variable formatting, and failure handling |
| [Template ownership](templates/README.md) | Separation between application templates, shared Git/quality defaults, and executable tools |
| [Ideas publishing guide](docs/ideas-file-release/publishing.md) | Packaging, validation, and single-ZIP upload (`mosaico-ideas.json`) |
| [Ideas file-release protocol](docs/ideas-file-release/README.md) | Immutable ZIP upload, device release directories, and single-response preview protocol |
| [Ideas local integration testing](docs/ideas-file-release/testing.md) | Runnable test server, TLS setup, test publishing, and device acceptance |
| [0.2 migration guide](docs/migration-0.2.md) | Breaking changes, state isolation, command mapping, and upgrade workflow |
| [0.2 software specification](docs/mosaico-tools-software-spec.md) | Formal requirements (`TOOL-*`), boundaries, and acceptance conditions |
| [GSP application preview](tools/gsp-sim/README.md) | Native PC simulator (`project sim`) and scene-only rendering |
| [Shared quality checks](tools/quality/README.md) | Central pre-commit checker (`check_project.py`) and Cppcheck usage |
| [Raylib native Iris services](components/esp_mosaico_raylib_iris/README.md) | Iris display/input/health wrapper used by `game build --target iris` |

## Quick start and workspace setup

Each consuming repository owns a `.mosaico.json` file with `schema_version: 2`
(relative paths resolve from that file). The CLI discovers `.mosaico.json`
upward from the current directory; pass `--workspace PATH` or set
`MOSAICO_WORKSPACE` to select another workspace.

```sh
# From a consuming workspace, prefer its root launcher:
python3 mosaico.py doctor
python3 mosaico.py iris app-update --project projects/app
python3 mosaico.py iris system-update --project projects/app
python3 mosaico.py iris test enter-recovery

# Or invoke this directory directly for source-tree testing:
python3 /path/to/esp-mosaico-utils/mosaico-tools/mosaico.py \
  --workspace /path/to/firmware-workspace doctor
```

## Command overview

```text
mosaico.py
├── doctor
├── project
│   ├── init / sim
│   └── package / validate / upload
├── game
│   ├── prepare / create / new
│   └── sim / run / build
├── account
│   └── login / status / logout
├── iris
│   ├── run / status
│   ├── list / claim / release / reconcile
│   ├── pair / forget-pairing
│   ├── takeover start / status / resume / abort / reconcile
│   ├── app-update / system-update
│   ├── flash / app-flash / run-app
│   ├── device-status / screenshot / restart
│   ├── logs / memory / crash / rpc
│   ├── operation-status / operation-reconcile
│   └── test enter-recovery / recovery-wifi
└── recover
```

Global options (`--json`, `--verbose`, `--workspace`, `--version`) apply across
commands (`iris logs --json` emits NDJSON). Run `python mosaico.py --help` or
`python mosaico.py <group> --help` for full options. There are no 0.1
compatibility aliases; see the [0.2 migration table](docs/migration-0.2.md).

## Common workflows

| Task | Typical command | Details |
| --- | --- | --- |
| Create or preview an app | `python mosaico.py project init my_app` / `project sim` | Uses `workspace.init_template` (names: 1–31 ASCII chars, Git 2.28+). See [Project templates](docs/project-template.md) and [GSP preview](tools/gsp-sim/README.md). |
| Create, simulate, or build a game | `python mosaico.py game create my_game` / `game build my_game --target iris` | Supports blank games and published Registry examples. See [Application integration](docs/application-integration.md#user-owned-raylib-lite-games). |
| Update or flash a device | `python mosaico.py iris system-update` / `app-update` / `flash` / `run-app` | `system-update` for layout/resources; `app-update` for code-only; `flash`/`run-app` for UART/Serial-JTAG. See [Device operations](docs/device-operations.md). |
| Restore base Vibe Mode | `python mosaico.py recover` | Fetches/caches reviewed bundles or uses `--recovery-bundle-dir` / `--source current`. See [Base firmware recovery](docs/recovery.md). |
| Pair TCP, share Gateway, or take over | `python mosaico.py iris pair` / `run` / `takeover start` | Multi-client Gateway leases, auto-selection rules, and safe handoff. See [Device operations](docs/device-operations.md). |
| Inspect live device evidence | `python mosaico.py iris device-status --json` / `screenshot` / `logs` | Verified identity, direct screenshots, logs, memory, crash, and operation status. See [Device operations](docs/device-operations.md#diagnostics-and-live-evidence). |
| Package and upload an Idea | `python mosaico.py project package` / `validate` / `upload` | Configures `mosaico-ideas.json` and uploads immutable draft ZIPs. See [Ideas publishing](docs/ideas-file-release/publishing.md). |

## Testing and run logs

Run the self-contained tool test suite from `mosaico-tools/` (or pass
`mosaico-tools/tests` from the repository root):

```sh
python3 -m pytest -q tests
```

Streaming build commands write full stdout/stderr bytes to a unique
`stdout-*.log` in the run directory (`raw.log` links to it and tracks progress)
while returning bounded 64 KiB diagnostic excerpts; sensitive output is never
spooled.

## One-command release check in Vibe

Use the Vibe launcher and a Python environment with requirements-ideas.txt:

```sh
python mosaico.py project release-check --project projects/my_app --output dist --json
```

The launcher supplies its trusted local audit tool. A standalone CLI without
that adapter stops rather than skipping source checks. Use a built firmware
and keep the expected SHA-256 with `--expect-sha256`. If the project lacks both
author config and listing, the first run creates templates and stops. Use
`--language en` to initialize in English. Fill them in, then rerun. A new
subdirectory contains report.json and, when checks allow, release.zip and
detail.html. Exit 2 means blocked, including missing category. Check the
report for manual review even on exit 0. No build, account or transfer occurs.

The top-level `checklist` separates unresolved questions (`ask`), recorded
choices, action items and checks for this transfer. `reminders` collects
unique stage reminders. Without `--json`, the CLI prints a readable summary.
With `--decisions FILE`, provide only explicit owner choices from a trusted
local JSON file outside the app. Required `project` is absolute or relative
to that file. Optional `public_id` must match `--update`. All preferences are
optional: `source` (public-repo, prepare-repo, source-archive, firmware-only),
`video` (prepare, reuse, skip), `screenshots` (keep, add-device).
Reuse the file across runs. It never changes ZIP contents, authorizes any
operation or clears blockers. A new ZIP always needs review of the actual
materials, privacy, account and destination.

## Prepare a software listing offline

From Vibe run `python mosaico.py project listing-init --project projects/my_app`
to create an editable Chinese detail page, change notes and missing author
configuration. Use `--language en` for English. New configurations use the
selected language as their device default. Existing settings are preserved.
Enter a numeric application version with or without one leading v. Keep the
firmware manifest unchanged. Heading emphasis is allowed. Give a concrete
return instruction alongside the Return to Vibe Mode label.
Fill all sections and tables, supply fonts, icons, a 16:9 cover and two distinct
480×480 app captures. Keep the declared paths aligned with the Markdown.

Run `python mosaico.py project listing-preview dist/release.zip --output dist/detail.html`
after packaging. The self-contained HTML uses only verified ZIP members.
Existing output files are protected. Package and validate return a separate
`listing.blockers` list. Software draft upload requires a complete listing
and a valid category. The local format validator still accepts older packages.
Check accuracy, licenses, screenshot provenance and video separately.

## Check a generated GSP application

From this directory run `python tools/check_app.py --project PATH` on a trusted
Hello-derived application with its original component layout. It compiles and
executes the project's C code with a host compiler and fake platform services.
Keep the matching tests/fixtures/template_contracts directory available.
Startup checks include display and bundle failure. Custom startup dependencies
need equivalent fixtures. Never report compilation failure as a pass.

Add `--scenario PATH/interaction.json` for real controller callbacks, simulated
time and observed text/visibility setters. For the unchanged starter use
`[{"expect":{"count":"00"}},{"tap":"say_hello","expect":{"count":"01"}}]`.
Each step dispatches one optional tap (scene callback), advances optional
integer milliseconds (`ms`), then checks `expect` by scene binding name. Require
at least one transition. Add cases for the intended app, including negative
and boundary states. The same run exercises the template battery bindings
through warning, countdown and cancellation. This helper supports C controllers
using the starter event, text and visibility APIs. It cannot establish pixel
output, physical cutoff or on-device timing. Also run the native simulator.

For a new Hello-based application with a private service key, use
`python mosaico.py project init my_app --phone-setup` from Vibe. This option
requires the bundled starter and disables remote screenshot capture to
protect the QR. See the [trusted LAN example](examples/phone_setup/README.md).

### Local UI language checks

Keep the agreed design, app, default, fallback and listing locales in the
application's `mosaico-locales.json`. For planned apps, record actual 480×480
captures, UI font repertoires and verification in `locale-evidence.json`.
Run `python mosaico.py project locale-check --project projects/my_app --json`
before release-check. Only the workspace consumes these two files. Neither
changes the release/1 schema. See Vibe `docs/localization.md` for both formats.
Use `publication_locale` for all listing text and `media_locale` for assets.
A third-language request defaults to a single English listing. Older plans
without a media locale inherit the original requested tag for media.
The CLI never adds a third launcher locale or a language field to the upload.

For existing applications use `project locale-check --project PATH --scope port
--original-locale es --plan-only --json` before editing. Repeat the original
language option for every source and target language. The read-only target
includes all original languages plus zh-CN and en for `port`, `rebuild`
(full reimplementation) and `ui-redesign`. For `minor` and `release-only`
preserve the original set. Repeat without `--plan-only` for acceptance.
The task scope is independent of the publication version and is never persisted.

### Settings entry planning

`python mosaico.py project settings-plan --app-type utility --json` returns
design advice without writing files. Pick utility, clock, fullscreen, game,
camera or minimal. New text-bearing designs default to Chinese and English.
Use `--project PATH` for the current locale plan or repeat `--locale` for the
approved set. Inspect existing navigation and pass `--existing-entry` to keep
it. Use `--text-free` for a UI without text, `--has-settings` for preferences
beyond language, `--phone-setup` when enrollment is needed, and
`--gesture-conflict` to avoid gesture shortcuts. This is a planning aid only.
It does not modify a project, add a service or require a new release field.

### Project README checks

For a bilingual source handoff run
`python mosaico.py project readme-check --project projects/my_app --json`.
Cross-link README.md and README_CN.md, and embed local Markdown images using
`preview/en/home.png` and `preview/zh-CN/home.png` plus the same action name
in each locale. Use real 480×480 captures. If a UI locale is unavailable,
record the actual app languages in the plan and identify the default UI in
the caption. Check the displayed language manually. This command does not
write files, change the website listing or alter the release ZIP.
