---
name: mosaico-ideas-upload
description: "Prepare bilingual Mosaico Ideas release ZIPs, validate Iris firmware and display resources, and create or replace cloud drafts through the ESP-Mosaico CLI. Use for metadata preparation, Iris packaging, project uploads, version updates and upload diagnostics; not for device flashing or submitting reviews."
---

# Mosaico Ideas draft uploads

Prepare `mosaico-ideas.json` in the consuming application repository, package one release ZIP offline, then
create or replace a draft through the Agent API. Upload success means a saved draft only; review and publication happen on the website.

## Vibe projects

For an application with sources, use the Vibe launcher from the selected
checkout: `python mosaico.py project release-check --project projects/my_app --output dist --json`.
Use the reported starter or correct fixable issues, keep the same tested
firmware digest, and rerun. Stop for missing assets, authorization, category
or provenance. Never invent any of them. Return the new report and preview.
Only use the individual operations below for narrower requests, existing
immutable ZIPs or a separately authorized upload.

Read the top-level `checklist` and `reminders` even on exit 0. On first
release ask the outstanding source, video and device screenshot questions
together. Pass trusted explicit preferences via `--decisions FILE` on reruns
and updates. Do not repeat settled questions or infer consent from a template.
Complete listed actions and review rights, privacy, preview, account and exact
draft destination before any transfer. The checklist never grants consent.

## Scope and entry points

- This skill owns the **minimal CLI/protocol packaging and draft-upload flow** only. Consuming workspaces (such as `esp-mosaico-vibe`) may layer additional listing standards, repository audits, demo-video guidance, and pre-upload previews on top of it.
- Use the consuming workspace's `mosaico.py` and pinned utils/ESP-Iris versions. This tools repository is not the application to upload.
- If the user requests only metadata or packaging, finish locally. For an authorized upload, resolve outstanding checklist items before transfer and reuse valid prior answers.
- Create with `--create`; replace using the cloud project's `public_id`. Never infer the target from a title, directory name or six-digit APP code.
- This flow excludes device writes, review submission and publication. Do not call `iris system-update` for packaging.

## Prepare content

To scaffold separately use `python mosaico.py project listing-init --project PATH`
from Vibe. With no locale plan, Chinese is the default and `--language en` selects English. A new
device default follows that choice. Preserve existing device preferences.
Supply actual steps for returning to Vibe Mode. Keep the eight generated sections, table headers and required rows. Fill the exact
firmware version, real tested environment, source availability, rights and
screenshot provenance. Preserve existing files. Supply a 16:9 first cover,
two distinct 480×480 captures, both device icons and change notes.

After packaging run `python mosaico.py project listing-preview RELEASE.zip --output detail.html`.
Use a new filename. Check the actual HTML and the returned ZIP hash.
Format validation alone does not clear listing.blockers. Resolve them before
upload. Local validation stays available for older archives.

Follow the [metadata rules](references/metadata.md) and [configuration template](assets/mosaico-ideas.json).
Preserve user content in existing configuration. Replace template titles, category ID, firmware paths, both language names and font paths with real values.
Prefer a concise `project.summary` based on the application's actual behavior; if omitted, the server may generate a truncated summary from the description content.
Before upload, fetch the target site's categories, select one matching `content_type` and put its integer ID in
`project.category_id`; see the metadata rules. Do not supply legacy `categories` or `license` fields,
or place account, project identity or APP codes in the upload ZIP.

Provide Chinese/English descriptions and a suitable icon where possible:

- Derive concise bilingual descriptions from code, existing READMEs and actual behavior; do not invent features or test results.
- Prefer an existing application icon. If absent, generate a suitable icon when the current task permits it and tools are available.
  Both languages may use the same source image, normalized by the packager into device format.
- This is best-effort content improvement, not an upload gate. Use an empty string when a description cannot be drafted reliably,
  and omit icon when none is suitable. Do not stop or repeatedly request assets solely for these omissions.
- Both language names and required fonts must remain valid. Changing another language's locale is not translation.

## Build and upload

1. Obtain the current `.irisfw` following [packaging and image checks](references/bundle.md).
2. Generate and validate the ZIP with `project package --project "$PROJECT" --output "$RELEASE_ZIP"`.
3. Independently recheck with `project validate "$RELEASE_ZIP" --json` if needed.
4. Only when upload is in scope, follow [login and upload](references/upload.md) to authenticate and create/replace a draft.

`project upload` reads an existing ZIP only; it neither builds nor generates resources, and has no `--skip-build`,
`--version`, `--expected-project-version` or upload-task polling arguments.

## Verify and hand off

Record `public_id`, `status: draft`, local version and archive SHA-256; include a draft link when the server supplies one.
Version and digest are local-artifact checks by the tool, not a server-issued verification receipt.
APP ID, six-digit code and device-release identity are cloud-generated; a draft without a code is still successful.

Every explicit replacement sends PATCH; the latest valid upload replaces the unsubmitted draft. If the cloud rejects an already-published application version,
report the error and have the author change the actual version and rebuild. Do not switch projects, fall back to create or edit the package version automatically.
If the response is lost, inspect the website first; repeating create is not a recovery mechanism. Report actual validation and cloud outcomes at handoff.

## Verify the return instructions

For the current Mosaico bootloader, start powered off, hold Power to turn
on and release when Vibe Mode appears. Holding AI while powering on is an
alternative. Check the installed bootloader or a verified in-app exit before
claiming device verification. An app update alone does not establish the
installed bootloader version. Boot selects ROM download mode.

## Carry the design through release

Read `mosaico-locales.json` and `locale-evidence.json` if present. A release-only
task never adds app languages or changes startup and fallback preferences.
Do not retrofit a language plan onto a legacy app to publish it. Keep both
launcher presentations even for a single-language application.
Use one language for title (except brand names), summary, all eight standard
sections, captions and changelog. Use `publication_locale` (zh-CN or en).
For other audiences use English copy by default. Do not append a duplicate
translation. Preserve existing content on updates and flag conflicts.

Use `media_locale` independently for artwork, authentic UI captures and
single-language video. Prefer minimal cover text. For example, an English
listing can show Spanish UI with English captions identifying Spanish.
Record actual per-file languages in `media_locales`. Explain any limited
UI support. Never simulate translation by replacing text in screenshots.
Never present unverified languages as tested. Refresh stale captions and
credits after recapture. Disclose system overlays with narrower coverage.
Run `project locale-check` for planned apps, then `project release-check`.
Keep device/zh-CN and device/en only. Never upload the local plan or evidence as manifest fields.
Review mismatches and check the final ZIP preview. Do not change an existing
app's languages during a release-only task.
