# Roadmap Addendum — Current Session Decisions

This addendum records decisions from 28 December 2026. Keep all development on the `Testing` branch. Do not merge to `Main` until the user has tested and approved the changes.

## Immediate next session: user-led section testing

1. The user will test the existing app sections and confirm that tabs/sections appear and work as expected.
2. If the checks are satisfactory, do a **small, focused code cleanup only**: obvious typos in application-authored text (British English), straightforward duplication, and confirmed low-risk issues. Do not launch the broad application-wide audit yet.
3. Keep the cleanup scoped, inspect the current Testing branch before editing, and report exactly what changed. Do not claim tests were run unless they actually were.
4. Continue recording any UI or functional problems the user discovers during testing and prioritise confirmed issues over speculative refactoring.

## Installer-only catalogue: agreed direction

Installer-only mode is intended to catalogue products found in the user's installer collection, not to infer where products are installed and not to verify purchase history. It should be useful to people who do not use DAZ CMS/Smart Content.

- The installer-only option already exists in the UI/settings, and CMS product import is guarded in this mode. Inspect the current implementation before adding duplicate functionality.
- The user has ordinary category folders such as `Clothing`, `Shaders`, and `Poses`, with nested subfolders such as `Clothing/A`, `Clothing/B`, etc. This is sufficient for initial real-world recursive scanning tests; do not assume the user has a more elaborate hierarchy such as `Aircraft/Military`.
- Recursive scanning should find supported installer archives and relevant manifests at nested depths. A child folder name such as `A` is an organisational subfolder, not automatically a product type.
- Keep product identity/metadata separate from archive paths and installed-content paths. Do not infer installed status from the existence of an installer.
- Keep records when an archive or manifest disappears where enough product identity has already been retained; represent missing installer evidence rather than automatically deleting the product record.
- Rescans should update existing records and avoid duplicates.
- Do not claim that files prove legal ownership or purchase. Describe them as products found in the user's installer collection.

## Separate SQLite database — agreed name and location

- Proposed installer-only product database filename: `Product_catalogue.sqlite3` (correct spelling).
- Store it in the same configured user catalogue folder as `catalogue.db`, reusing the existing folder setting and avoiding a separate path configuration if feasible.
- Keep it independent of CMS/MariaDB operation. Do not assume the existing `metadata.sqlite3` means the main catalogue already supports SQLite; inspect the database layer and verify schema, queries, transactions, and migrations.
- Preserve the existing CMS/PostgreSQL and optional MariaDB workflows.
- Ensure installer-only mode does not modify the existing catalogue database unintentionally and that mode switching is non-destructive.
- Use a schema version/migration approach where appropriate.

## Optional future feature: read-only DAZ account product information

This is a **future investigation**, not part of the immediate implementation and must not delay the current 3D Content Catalogue work.

Potential value: let users connect to their DAZ account and import product information only—no product installer downloads and no installation from the catalogue. This could complement local installer scanning by listing account-associated products for which the user has no local installer archive.

Before implementation:
- Verify whether DAZ provides a supported third-party authentication method and a supported API/interface for retrieving account-associated product information.
- Confirm DAZ terms, permissions, scopes and what product/entitlement information the interface actually returns. Do not assume a downloadable product list proves every historical purchase or entitlement.
- Prefer an official supported authentication flow. Do not copy undocumented DIM requests or rely on undocumented endpoints without assessing support and terms.
- Do not store passwords by default. If remembering a login is supported and genuinely necessary, use Windows-protected credential storage (for example Credential Manager/DPAPI-backed protection), not a salted hash, because a password needed for login must be recoverable. Prefer a suitable revocable token if DAZ supports one. Never log credentials or tokens; provide a disconnect/delete-credentials option.
- Be clear that local credential protection cannot guarantee safety on a machine already controlled by malware.
- Keep account data distinct from local installer evidence and installed/CMS data, with an optional account-import feature.
- The user's separate future DIM-style installer is a different project and may handle login, downloads and installation. The catalogue's proposed account feature would only import information.

Public DAZ documentation previously found suggests current DIM versions use OAuth 2.0/browser-based login and has a documented Remember Me behaviour, but the exact credential storage mechanism and a supported third-party account-product API have **not** been verified. Re-check current official DAZ documentation before relying on these findings.

## New next-session handover prompt

Copy/paste this at the start of the next session:

> We are continuing the **DAZ 3D Content Catalogue** in `MediaMetaDude/3D_Content_Catalogue`, on the **Testing** branch only. Keep **Main** untouched until I test and approve the changes.
>
> First, read `TODO_ROADMAP.md` and `ROADMAP_ADDENDUM.md` on Testing and inspect the current code. Do not assume prior notes mean a feature is fully implemented; verify it. Do not claim tests passed unless actually run.
>
> **Immediate task:** I am going to test the app's sections/tabs to check they appear and work. Help me address any confirmed problems. If they are all okay, do a small, cautious code cleanup only—obvious safe fixes and duplication, British English in our own UI/messages/docs, and no broad refactor yet. Preserve DAZ-supplied product names, creator names, metadata and tags as provided.
>
> The remaining major catalogue feature is **Installer files only**. Its option already exists and CMS product import is guarded, but inspect the current implementation before changing anything. The goal is a persistent catalogue of products found in local installer collections, not a catalogue of installed-content paths and not proof of purchase. My real folder structure is ordinary categories such as `Clothing`, `Shaders`, and `Poses`, with nested folders such as `Clothing/A`, `Clothing/B`, etc. Recursive scanning must handle nested folders; do not treat arbitrary subfolder names like `A` as product types. Keep installer archive paths distinct from installed-content paths; retain product records when archives/manifests disappear where possible; rescans must not duplicate records.
>
> The agreed separate SQLite database filename is `Product_catalogue.sqlite3`, in the same configured catalogue folder as `catalogue.db`. Inspect the current database architecture before implementing it. Do not assume `metadata.sqlite3` means the main catalogue already supports SQLite. Keep existing DAZ CMS/PostgreSQL and optional MariaDB workflows intact; installer-only must run without a CMS/database server if SQLite support is implemented.
>
> I will test the full installer-only feature at home using my actual folders. Do not ask me to test from the slow external drive before the feature is ready.
>
> A possible later enhancement is optional **read-only DAZ account product-information import** (no downloads or installs). Investigate only after the current catalogue priorities; first verify official supported authentication and account-product API access. Do not store passwords by default, and if remembering credentials becomes necessary, use Windows-protected credential storage rather than hashing a password that must be sent to DAZ. This is separate from my future DIM-style installer project, which would handle account login, downloading and installation.
>
> Once the installer-only mode is implemented and tested, then do the full code audit/cleanup, regression testing, standalone Windows packaging and clean-VM testing. Keep all changes on Testing until I approve them.


## Session addendum — 30 December 2026 (evening)

The latest status and full handover prompt are recorded in `TODO_ROADMAP.md`. Key points:

- Catalogue source mode persistence was manually tested for both modes, and the Installer-only Full Import guard correctly blocks DAZ CMS import.
- User ran `python -m unittest discover -s tests -v`: 23 tests passed.
- HDRI review is closed for now with no code change: DAZ appears to categorise HDRI products inconsistently, often under Iray/Materials and sometimes Render Settings. Do not add an HDRI main Type without stronger evidence or an explicit user decision.
- Archive tracking/rescanning and export/import settings, the obsolete-thumbnail cleanup scenario, and URLs/docs are user-reported tested/implemented. Do not repeat those tests without a concrete reason.
- Tag persistence after Full Import/full scan remains pending. Back up the user-tags DB and inspect its schema and rejected-CMS-tag representation before editing any rows.
- Installer-only scanning/classification, separate main-catalogue SQLite architecture, and Windows standalone packaging remain unfinished.
- Keep working on Testing only; Main remains untouched.
## Session addendum — 2 January 2027: Product Catalogue first

The user has chosen to make the Product Catalogue the primary workspace, with DAZ CMS optional rather than a separate CMS Installs destination.

- The visible CMS Installs results tab is removed from the tab bar; its underlying widgets are retained for now because the existing refresh/display code still depends on them. Do not delete its UI/controller code until the data and display paths have been safely consolidated.
- The Product Catalogue toolbar now exposes optional **Import CMS** and **Update CMS** actions beside installer scanning. Installer scanning is labelled **Scan Installers**.
- Thumbnail icons/cells were enlarged from 120px / 170×205 to 140px / 190×235 to prioritise readable product recognition. The Tags thumbnail view retains its existing sizing.
- The Product Catalogue query already sorts alphabetically by product name (A–Z), including after refresh. Keep that as the default.
- The intended next design is a rounded, readable installation-status badge per product, distinguishing **Installed via DIM**, **Manually Installed**, and **Not Installed**, plus an installation-status filter. This visual badge/filter is **not yet implemented**. Existing product-detail/manual-status and CMS/DIM detection code should be inspected and reused rather than reinvented.
- User asked for a visible semi-working preview quickly. Changes are on `Testing` only. They have not yet been run in the user's environment; do not claim runtime testing passed.
- Next: inspect the current diff, run available static/unit checks if possible, fix any confirmed startup/UI issues, and only then continue consolidating stale CMS-only code. Keep `Main` untouched until the user tests and explicitly approves.