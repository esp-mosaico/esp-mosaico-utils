# Publish a Mosaico Ideas file collection

The [Ideas file-release protocol](README.md) uses one immutable ZIP upload and
direct device manifest GET requests. Uploading creates a **draft**; publication
is separate. Ordinary Ideas cannot contain Vibe Mode or bootloader components
(Vibe Mode self-update remains outside this protocol).

## 1. Install host dependencies

```sh
python3 -m pip install -r mosaico-tools/requirements-ideas.txt
```

Display generation also requires the platform's FreeType/libraqm runtime.
Device resources are generated before the ZIP is frozen; uploading never
rebuilds them.

## 2. Fetch a valid `category_id`

```sh
curl --fail --silent --show-error "https://mosaico.ai/api/v1/categories?group=software"
```

Use `group=hardware` for hardware projects. Select a category by
`name`/`name_en` and place its integer `id` in `project.category_id` (replace
placeholder `123` below; IDs depend on the server and must not be guessed).

## 3. Configure `mosaico-ideas.json`

Keep this author configuration in the application directory:

```json
{
  "schema": "mosaico-ideas/project-release/1",
  "project": {"title": "Bilingual demo", "summary": "An offline bilingual demonstration.", "content_type": "software", "category_id": 123},
  "firmware": "build/demo-system-update.irisfw",
  "website": {"readme": "website/readme.md", "covers": ["website/cover.png"]},
  "device": {
    "default_locale": "zh-CN",
    "presentations": {
      "zh-CN": {"name": "双语示例", "description": "下载后可离线切换语言。", "font": "assets/NotoSansCJK-Regular.ttc", "icon": "assets/icon.png"},
      "en": {"name": "Bilingual demo", "description": "Switch languages offline after downloading.", "font": "assets/NotoSansCJK-Regular.ttc", "icon": "assets/icon.png"}
    }
  }
}
```

- Each locale defaults to `mode: "generate"`, or can use
  `{"mode": "prebuilt", "display": "device/en/display.json"}` with adjacent
  font/icon files (mixing generated and prebuilt fields in one locale is
  rejected).
- Provide both `zh-CN` and `en` names and fonts; generated descriptions and
  icons may be omitted or empty, though supplied assets must still pass format
  and size checks.
- `project.summary` is optional and may contain up to 500 Unicode code points.
  Providing one is recommended; otherwise, the server may generate a truncated
  summary from the description content. It is included in the ZIP.
- Do not supply `categories` or `license`. Website paths are relative, and
  README-referenced images must appear in `resources` or `covers`.
- See [mosaico-ideas.schema.json](../../mosaico-ideas.schema.json) for all
  fields and limits.

## 4. Package, validate, sign in, and upload

```sh
# First build the application's system-update-bundle target with ESP-IDF.
python mosaico.py project package --project projects/demo --output dist/release.zip
python mosaico.py project validate dist/release.zip --json
python mosaico.py account login
python mosaico.py project upload dist/release.zip --create --yes --json
# Replace an unsubmitted draft using its cloud project public_id:
python mosaico.py project upload dist/release.zip --update PUBLIC_ID --yes --json
```

- `project package --bundle PATH` overrides the configured `.irisfw` path.
  Packaging is offline and deterministic.
- Packaging and upload validate ZIP structure, all hashes, the Iris
  firmware/product layout, actual image encoding, MIFF glyphs, and complete
  Chinese/English dependency sets, rejecting extra/missing files, links,
  traversal, ambiguous paths, animations, and unsupported firmware components.
- Uploads send a synchronous Agent API `POST`/`PATCH` request with a single
  `release` multipart file and return `public_id` and `status: draft` (no
  six-digit app number, draft version, or async receipt is needed). Writes are
  never retried automatically; if a response is lost, check the website before
  creating another project.
- Pass `--server` to select the API origin and `--ca-file` to trust a private
  test CA. `project.category_id` is required before upload (including `--update`
  replacements, which replace all metadata). For `invalid_category`, re-fetch
  the category list, fix `mosaico-ideas.json`, and repackage.

See the [OpenAPI contract](api.openapi.yaml) and
[local integration testing](testing.md) for server requirements, TLS setup,
explicit test publication, and device acceptance.
