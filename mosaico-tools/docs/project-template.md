# Workspace project template descriptions

`mosaico.py project init NAME` reads the JSON description selected by
`workspace.init_template` in the consuming workspace's `.mosaico.json`.
Relative configuration paths resolve from the workspace root. Workspaces may
point `workspace.init_template` either to a workspace-owned template description
or to a built-in template under `mosaico-tools/templates/` (such as
`templates/hello_world/mosaico-template.json`), and there is no implicit
default: a workspace without `workspace.init_template` can run other commands,
but `project init` reports a configuration error. A directory is not a valid
template description.

The workspace or template author owns the application sources and template
description; Mosaico Tools owns the format, rendering, validation, and
exclusive output creation. The renderer has no predefined application file
list, name, or source language. After rendering, the creator supplements missing
files from its shared Git/quality profile and initializes an independent Git
repository on `main`. Editing application template sources and rules requires
no tool changes. See [template ownership](../templates/README.md) for the
boundary between templates and executable tools.

## Description format (schema version 1)

For example, a workspace can keep `templates/basic/description.json` beside
`entry.txt` and `payload.dat`:

```json
{
  "schema_version": 1,
  "paths": {
    "common": {
      "base": "workspace",
      "path": "shared/library",
      "required": "directory"
    }
  },
  "files": [
    {
      "source": "entry.txt",
      "destination": "source/entry.txt",
      "replacements": [
        {"pattern": "^App: original$", "replacement": "App: {{project_name}}"},
        {"pattern": "^Link: original$", "replacement": "Link: {{common|json}}"}
      ],
      "append": "\nProject: {{project_path}}\n"
    },
    {"source": "payload.dat", "destination": "assets/payload.dat"}
  ]
}
```

`schema_version` and a nonempty `files` array are required; `paths` is
optional. Unsupported fields and versions are rejected before any files are
written.

Each file entry has:

| Field | Meaning |
| --- | --- |
| `source` | Required file path relative to the description's directory. |
| `destination` | File path relative to the generated project; defaults to `source`. |
| `replacements` | Optional ordered array of text replacement rules. |
| `append` | Optional text appended after all replacements. |

Source and destination paths use `/` separators. Absolute paths, traversal,
Windows reserved names/characters, source symlinks, sources outside the template
directory, duplicate destinations (including case-only differences), and
file/directory conflicts are rejected. `.git` metadata is forbidden in generated
paths. Only listed application files are copied. Without text rules or `append`,
a file is copied byte for byte, including binary files.

Each replacement requires a Python regular expression `pattern` and a literal
`replacement` string. Matching uses `MULTILINE`; transformed sources must be
UTF-8, and CRLF is normalized to LF. `count` is an optional positive integer
(default `1`); the actual number of matches must equal it. Missing or ambiguous
matches fail before output creation. Replacement text supports the variables
below, but does not expand regex backreferences or execute code. Source text
itself is not interpolated. `append` supports the same variables.

## Variables and resource paths

`{{project_name}}` is the validated application name. `{{project_path}}` is the
generated project's path relative to the workspace root, with `/` separators.

Each key in `paths` declares another variable. Names use ASCII letters, digits,
and underscores, cannot start with a digit, and cannot replace a built-in
variable. Every entry requires `base` and `path`. Supported bases are:

| Base | Anchor |
| --- | --- |
| `workspace` | Consuming workspace root. |
| `template` | Directory containing this description. |
| `utils` | Containing `esp-mosaico-utils` repository root. |
| `tools` | `mosaico-tools/` directory inside `esp-mosaico-utils`. |
| `bsp` | Workspace-configured `dependencies.bsp`. |
| `esp_iris` | Workspace-configured `dependencies.esp_iris`. |
| `engine` | Workspace-configured `dependencies.raylib`, or the cached Raylib toolchain directory when unset. |

`path` is relative to that anchor; `.` selects the anchor itself. When a path
variable is used, its value is computed relative to the **destination file's
parent directory**, so a template may move files or use nested project layouts.
On Windows, the destination and referenced resources must share a drive.

The optional `required` field is `file` or `directory`. It checks for that
resource during preflight. Omit it for dependencies that may be downloaded or
initialized later; the tool never downloads dependencies automatically during
`project init`.

Variables support `{{name|format}}`:

| Format | Result |
| --- | --- |
| `raw` (default) | Unquoted text. |
| `json` | A JSON string, also usable as a YAML double-quoted value. |
| `cmake` | Escape CMake string characters; surrounding quotes and variables such as `${CMAKE_CURRENT_LIST_DIR}` belong in the description. |
| `shell` | Quote a command argument for the host platform, as in CLI command hints. |

Unknown variables and formats are errors. Descriptions are data: they cannot
import Python, run commands, or choose executable rendering hooks.

## Output and failure handling

The command validates and renders all entries before reserving the destination.
Existing targets are rejected, including empty directories and symlinks. A write
failure removes only files and directories created by this operation; unexpected
external content is retained and reported in `cleanup_errors`.

### Dry-run and JSON output

`--dry-run` performs the same preflight without creating a project or run-log
directory. JSON output identifies the description in `template`, includes
`git.status` (`planned` or `initialized`), `git.branch`, and the quality guide
and setup commands, and returns the actual destination file list in `files`
(including supplemented management files, excluding `.git` internals). Device
commands and the workspace's `default_project` are unaffected.

### Git initialization and shared quality files

Creation requires Git 2.28+. Missing Git fails before writing; a Git
initialization failure retains the new source directory and reports a recovery
command. No files are staged, no commit or remote is created, and hooks are not
installed.

Templates may supply their own management files: exact filenames are preserved,
not merged, and reported in `quality.preserved_files`. Case-only or
file/directory collisions with the shared files fail. Shared configuration comes
from `mosaico-tools/templates/common/git_quality`, itself a schema v1 profile.
Generic quality checks live in `mosaico-tools/tools/quality`; generated hooks
reference that workspace dependency through relative paths, while projects retain
only their policy, configuration, and guide. Keep the workspace's utils
revision pinned and available when running these hooks. See
[template ownership](../templates/README.md).
