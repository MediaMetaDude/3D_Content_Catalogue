# 3D Content Catalogue — TODO & Roadmap

**Working branch:** Testing  
**Stability rule:** keep Main as the known-good fallback. Test changes on Testing; merge to Main only after the user has tested them and confirmed they work.

Status labels: **DONE** = implemented and previously checked; **TESTING** = implemented but needs hands-on verification; **IN PROGRESS** = partial implementation; **TODO** = not yet completed or status needs confirming.

## Six agreed priorities

### 1. Product classification, Browse by Type, filtering and sorting — IN PROGRESS / TESTING
- [x] Initial Browse by Type UI pass: main-type selector, subtype selector, free-text search, Clear button.
- [x] Search can match product name, creator, store, product ID, category and existing tags.
- [x] Existing text/table and thumbnail result views remain in use.
- [ ] User to test the latest UI on Testing with newly acquired products.
- [x] Move Default Load classification logic into `metadata/classification.py` so classification rules are not kept in `main.py`.
- [x] Store raw DAZ CMS category paths, content types, Default Load types and keywords in the app metadata database; keep these distinct from user tags.
- [x] Update the classification and Browse by Type code on Testing to use DAZ CMS Default Load metadata as the main-type source, and adjust primary-type selection and dropdown/filter behaviour.
- [x] Add HDRI path detection and remove the regex dependency from that check after a startup `NameError: re is not defined` issue.
- [ ] **Still paused:** Product-specific Default Load classification tuning and exception rules remain on hold until the user has the full database, product files and thumbnails. The latest Browse by Type work is limited to presenting existing CMS category assignments and should be tested against the category export.
- [ ] Confirm HDRI appears as its own main type/subtype where appropriate, distinct from Lights.
- [ ] Re-test mixed products and Browse by Type filtering (especially Cameras, environments, props and scenes) using actual CMS records and thumbnails before making further rule changes.
- [ ] Fix Browse by Type subtype filtering: a product tagged `Alley` appears in a free-text search when no subtype is selected, but disappears when a subtype such as Exteriors is selected. Review how descriptive tags map to curated subtypes (e.g. Alley → Exteriors) without making matching overly broad.
- [ ] Investigate why the Browse by Type table's Type column displays `_Daz` instead of the same product type/category wording used elsewhere; confirm the correct field and standardise the column.
- [ ] When the full DB and product files are available, validate the subtype hierarchy against the existing DAZ CMS findings; do not repeat the CMS investigation or invent new taxonomy items.
- [x] Browse by Type now reads the cached DAZ CMS category hierarchy (cms_category_paths) for main types and subtypes, instead of deriving the browse menu from Default Load types alone.
- [x] Display-map the top-level DAZ category Wardrobe as Clothing while preserving the original CMS path in the metadata database; category subtypes remain intact.
- [ ] Test Browse by Type category and subtype filtering against real products, especially Clothing/Footwear, Materials/Wardrobe, Cameras, Environments, Props and Scenes.
- [ ] Keep product-specific classification fixes paused until real files and thumbnails are available; do not create a generic Wardrobe display category.
- [ ] Keep renderer compatibility, Genesis generation, coverage, and use-case flags such as “Ready to Render” as attributes/tags where appropriate, not as product types.
- [ ] Review how multi-category products should be represented and ensure counts/results behave correctly.

- [ ] Test the three-level Browse by Type cascade against every entry in `data/root_categories.txt`; verify simplified Pose/Animation labels preserve the underlying source paths, and deeper descendants appear as a joined third-level label.

### 2. Archive tracking, rescanning and missing/moved files — USER-REPORTED TESTED
- [x] User reports this area has already been tested using the export/import settings workflow. Do not repeat the same test without a concrete reason.
- [x] Archive tracking/rescanning work was reported as completed; retain product records when archive/manifest evidence disappears where possible.
- [ ] If a specific archive-path or missing/moved-file regression is later observed, investigate that case rather than reopening the whole section.

### 3. Searchable tags and personal notes — IN PROGRESS
- [x] Existing catalogue tags are searchable in the main catalogue and Browse by Type.
- [x] Add a tag_vocabulary table to metadata.sqlite3, seeded from suggested terms in data/tag_vocabulary.txt and actual DAZ CMS keywords.
- [x] Existing stored CMS keywords are backfilled into the vocabulary when the metadata database opens; CMS refreshes also add their keywords to the vocabulary.
- [x] Add a product-page tag picker that allows selecting a vocabulary term or typing a new manual tag, adding it to user_tags, and removing user-assigned tags without deleting CMS keywords.
- [x] Show DAZ CMS keywords, existing catalogue tags and manual tags as separate groups on the product page.
- [x] Main catalogue, Advanced Search (Tags field) and Browse by Type search now also match DAZ CMS keywords, CMS category paths and manual tags from the metadata database.
- [ ] Test vocabulary seeding and manual tag add/remove on the product page, including a product without a matching DAZ CMS record; verify tags persist after closing/reopening the app and after a CMS refresh.
- [ ] Improve the Tags field hint: use label `Tags` and an example placeholder such as `e.g. Sky, Cloud, Ground` instead of `Tags (comma-separated)`. User may make this wording change directly in the UI file.
- [ ] Keep tag entry forgiving: both `Sky,Cloud,Ground` and `Sky, Cloud, Ground` should parse correctly; spaces after commas should be encouraged by the placeholder, not required by the parser.
- [ ] Decide and implement the curated tagging workflow, including how tags are added, edited, and normalised.
- [ ] Keep user-entered tags/notes separate from noisy DAZ CMS keywords; do not import vendor_words wholesale.
- [ ] Verify tags remain searchable and intact after editing, importing, exporting and restoring the catalogue.
- [ ] Confirm whether personal notes need a dedicated field/UI or whether current description/notes handling is sufficient.

### 4. Backup, restore and repair — VERIFY
- [x] Backup/export and import controls are present in the UI.
- [ ] Run an end-to-end backup/restore test on a copy of the catalogue, including products, archives, stores, URLs, tags and image paths.
- [ ] Check error handling for incomplete or incompatible backups and ensure a failed restore does not leave a half-restored catalogue.
- [ ] Document a safe recovery procedure before making larger schema changes.

### 5. Custom thumbnails and thumbnail cache — MOSTLY DONE; TESTING
- [x] Persistent thumbnail cache is stored under the configured catalogue folder.
- [x] Thumbnail Cache tab has update and obsolete-cache cleanup controls.
- [x] Cache can be reused after restarting; it should not need rebuilding on every launch.
- [x] User reports testing obsolete-thumbnail cleanup by removing a product from DAZ, updating the database, then using **Remove Obsolete Images**.
- [ ] If a specific cache-update or artwork-change regression is later observed, investigate that case rather than repeating the confirmed obsolete-image test.
- [ ] Investigate products without usable thumbnails; latest reported cache run had 203 products without usable thumbnails out of 3,303 checked.
- [ ] Confirm newly acquired products can be matched to suitable artwork without assigning DAZ Runtime/Support images as product artwork.

### 6. Readmes, documentation and original product pages — USER-REPORTED IMPLEMENTED / TESTED
- [x] Product URL actions are grouped on Edit Product: Check / Make URL, Test URL, Save URL.
- [x] View Product displays the saved URL and its status read-only.
- [x] Initial URL checks were tried with DAZ, RenderHub, Renderosity and Renderotica.
- [x] User reports this section is implemented and tested.
- [ ] Only reopen URL/documentation work if a concrete defect is found; removed products and 404s remain valid outcomes and do not by themselves prove URL generation is broken.

## Stylesheets and visual readability

- [x] Review QSS styles on Testing after user reported visibility/readability problems.
- [x] `styles/Light Grey.qss`: changed selected-item/text foreground from pale grey to dark slate on the pale-blue selection background to improve contrast. Commit: `57556aa2407992b6565bf61601c484ffcefbd41f`.
- [x] `styles/Elegant Grey.qss`: changed button backgrounds to darker greys for readable white button text, softened disabled-button text, and changed `QLabel` text from black to light grey/white for dark product panels and the “No thumbnail available” message. Commit: `fe451cbebe3587196122eb1fb9c3dd58ea2b77b6`.
- [ ] User to test Elegant Grey on the Catalogue tab: product details, button normal/hover/pressed/disabled states, and “No thumbnail available” message. If light-background labels become unreadable, add targeted widget-specific selectors rather than changing all labels globally.
- [ ] Other themes were mostly left unchanged; do not modify them without a reported issue.

## Other implementation and regression checks

### Completed or previously checked
- [x] Fixed the startup classifier issue by removing the `re` dependency from the HDRI path normalisation check; user reported the app looked better afterwards. Commit: `5574da6db4d0e5e395d1a5bb733fe0970cc5a4f9`.
- [x] MariaDB port input sizing/stepper layout was corrected in Settings.
- [x] DAZ CMS installation-status preload/cache was added; reported startup status was ready with 3,319 product names cached, and the first View Product opening delay became effectively instant.
- [x] URL Actions moved from View Product to Edit Product, leaving View Product read-only for the saved URL/status.
- [x] Main window startup maximises to the available screen; duplicate/dynamic tab construction was previously investigated.
- [x] Thumbnail cache tab and persistent cache were added.

### Outstanding / verify
- [ ] Apply the same graphical sizing fix to the SQL port input on the DAZ CMS Import tab.
- [ ] Fix tables on non-Catalogue tabs that appear squashed/compressed; check column sizing and layout stretch behaviour across tabs.
- [ ] Exclude the DAZ CMS catch-all folder/category `LOCAL USER` from product imports without excluding legitimate products with similar names.
- [ ] Review the Browse by Type Type-column value (`_Daz`) and align its displayed meaning with Product Type/Category columns on other pages.
- [ ] Confirm DAZ CMS status/preload and shutdown behaviour over repeated cold starts, including when CMS is unavailable.
- [ ] Re-test Store tab keyboard behaviour (Enter key) and store-prefix handling.
- [ ] Verify product URL behaviour for missing, removed, or unusual store products, including any .dsx/image metadata handling that affects matching.
- [ ] Run a focused performance/regression pass after Browse by Type changes, including text and thumbnail modes.
- [ ] Keep changes scoped and avoid broad cleanup while the current features are being tested.

## Catalogue source modes
- [x] Add a first-run and Settings choice between “Installer files + DAZ CMS” and “Installer files only”; persist the selection in settings.
- [x] In “Installer files only” mode, prevent DAZ CMS product import so CMS classifications are not silently applied.
- [ ] Complete installer-only mode: derive Type/subtype from the configured installer folder hierarchy, adapt Browse by Type to use those folder-derived classifications, and ensure search filters only expose available data.
- [ ] Verify mode switching is non-destructive and does not overwrite manual categories or tags.

## DAZ CMS taxonomy decisions to preserve

- Use CMS types/categories as evidence, not as a taxonomy to expose unchanged to users.
- Preset/Wearables is redundant with clothing classification; do not make it a separate type.
- Preset/Layered-Image is a material application method (DAZ Layered Image Editor/LIE); classify under Materials and optionally tag LIE.
- Preset/Morph/Apply and Preset/Morph/Remove describe operations, not product categories. Classify by purpose, such as character, body morph, head morph or expression.
- Merge “Shader Sets” and “Shaders” under one consistent Shaders label.
- HDRI investigation (30 December 2026): sample Dreamlight products and the user's database review suggest DAZ does not apply a consistent standalone HDRI category; products commonly appear under Iray, Materials, or Render Settings depending on vendor/content. Leave existing classification unchanged for now; do not create an HDRI main Type based on product names alone. Revisit only if installer/CMS evidence establishes a reliable distinction or the user chooses a manual HDRI tag/subtype.
- Keep Documents and Utilities; both have useful content in the user's library.
- Treat “Ready to Render” as a use-case tag, not a product type.
- Do not use file extensions such as .duf, .ds, .dsa, .dsb, .dse, or .dsx as reliable product-type metadata.
- CMS tblKeyword, vendor_words, auto_words and user_words are not a trustworthy ready-made tag taxonomy.
- “Scene” and “Set” are inconsistently used in CMS data. Classify actual product purpose and keep user-owned saved scenes distinct from store products.

## Next session: test-first plan

1. Product-specific Default Load classification tuning remains paused until the full database, installed product files and thumbnails are available. The current Browse by Type change uses existing CMS category assignments and a display-only Wardrobe to Clothing mapping; test it without inventing product-specific rules.
2. Review/test `styles/Elegant Grey.qss` on the Catalogue tab after syncing commit `fe451cbebe3587196122eb1fb9c3dd58ea2b77b6`: product details, buttons in normal/hover/pressed/disabled states, and the “No thumbnail available” message. Fix any remaining contrast issues with targeted selectors.
3. Keep `styles/Light Grey.qss` selected-text contrast change (`57556aa2407992b6565bf61601c484ffcefbd41f`) as a separate improvement; no further changes unless testing reveals a problem.
4. For independent UI work, tackle confirmed self-contained issues: compressed tables on non-Catalogue tabs, SQL port control sizing on the DAZ CMS Import tab, and excluding `LOCAL USER` from CMS product imports. Keep changes scoped.
5. Once full DB/files/thumbnails are available, visually verify main types, HDRI separation, Cameras filtering and mixed products. Then address remaining Browse by Type subtype matching and the `_Daz` Type-column display using the already-collected CMS data, not guesses or a repeated investigation.
6. Keep other roadmap tasks (archive tracking, tags/notes, backup/restore, thumbnail cache, URLs/readmes, regression tests) pending as recorded; only merge to Main after the user tests and approves.

---

## Installer-only, database and release plan

### Finish installer-only mode first
- [ ] Derive installer-only Type/subtype from the user's configured installer archive folder hierarchy (for example, `Aircraft/Military` → Type `Aircraft`, subtype `Military`; top-level folders such as `Boats` and `Cars` remain useful types).
- [ ] Keep the installer archive root distinct from the installed-content root; do not accidentally classify products using the generic install root or archive filenames.
- [ ] Make Browse by Type and relevant search/filter controls use folder-derived classifications in installer-only mode, without requiring DAZ CMS data.
- [ ] Ensure switching modes is non-destructive: do not erase CMS metadata, manual categories/tags, product records, or archive paths.
- [ ] Check that no startup/background task or UI path still requires CMS when installer-only mode is selected.
- [ ] User will test on their main machine when home; avoid asking them to test from the slow external drive before the feature is complete.

### Investigate SQLite for installer-only mode
- [ ] Inspect the database access layer and map which tables and app features currently use PostgreSQL/MariaDB versus SQLite metadata storage.
- [ ] Determine the safest design for a main catalogue stored in SQLite in installer-only mode, while preserving existing PostgreSQL/MariaDB support for CMS users.
- [ ] Python includes the `sqlite3` module in standard builds, so verify whether the packaged Python runtime already supplies the needed SQLite library before deciding whether a separate DLL is required.
- [ ] Do not assume the existing `metadata.sqlite3` file means the main product catalogue already supports SQLite; verify schema, queries, transactions and migrations first.
- [ ] Keep this as a separate implementation step after installer-only behaviour is mapped; avoid a broad database refactor unless the current architecture requires it.

### Standalone Windows packaging and clean-VM testing
- [ ] Choose and document a packaging approach that bundles Python, PySide6, app modules, UI/style files, tag/category vocabulary files and required runtime resources.
- [ ] Produce a user-facing executable/package that does not require users to install Python or the app's Python dependencies separately.
- [ ] Store writable database/config/cache data in appropriate user-writable locations, not in a potentially read-only application bundle.
- [ ] Detect optional/external dependencies clearly. Do not bundle a database server by default if the app can use an existing DAZ PostgreSQL service or a user's configured MariaDB service.
- [ ] Test installer-only mode on a fresh Windows VM with no DAZ CMS/database service; it should work with SQLite if that backend is implemented.
- [ ] Test the CMS workflow separately on a fresh Windows VM with DAZ Studio/CMS installed; detect the existing PostgreSQL connection rather than hard-coding a version or port.
- [ ] Test MariaDB as a separate supported configuration.
- [ ] Verify first-run setup, settings persistence, installer scanning, thumbnails, database creation, errors and operation without development-machine files.
- [ ] Keep the clean VM/snapshot repeatable so fixes can be retested from a clean state.

### Audit and release
- [ ] Only after installer-only mode is implemented and tested, perform the broader code audit and cleanup.
- [ ] Then complete regression testing, README/user documentation, known limitations and release packaging.
- [ ] Keep work on the Testing branch; merge to Main only after the user tests and approves it.

---

## Session handover prompt

Copy/paste this at the start of the next session:

> We are continuing the **DAZ 3D Content Catalogue** project in `MediaMetaDude/3D_Content_Catalogue`. Work on the **Testing** branch only; leave **Main** untouched until I have tested and approved the changes.
>
> First, read `TODO_ROADMAP.md` on Testing and inspect the current code before changing anything. Keep changes focused and report what was actually changed; do not claim tests passed unless they were run.
>
> **Immediate priority: finish Installer files only mode before the broad audit/code cleanup.** The first-run and Settings choices already exist: “Installer files + DAZ CMS” (`cms_and_installers`) and “Installer files only” (`installer_only`). CMS product import is guarded in installer-only mode, but the feature is not complete.
>
> Implement installer-only classification from the configured **installer archive folder hierarchy** (e.g. `Aircraft/Military` → Type Aircraft, subtype Military; separate top-level folders such as Boats and Cars). Keep the installer root distinct from the installed-content root. Make Browse by Type and relevant search filters use folder-derived data in this mode. Switching modes must not erase or overwrite existing CMS metadata, manual categories/tags, product records or archive paths. Check for background/startup CMS dependencies too. Do not ask me to test until the feature is ready; I will test at home because the external drive is slow.
>
> After that, inspect the database architecture to determine whether installer-only mode can use SQLite as its main catalogue database. The existing `metadata.sqlite3` stores DAZ metadata, but do not assume the main product catalogue already supports SQLite. Python normally includes the `sqlite3` module, so verify whether an extra SQLite DLL is needed for the chosen packaged runtime. Preserve PostgreSQL support for DAZ CMS users and MariaDB support for users who configure it; do not bundle a database server unnecessarily.
>
> Then package the app as a self-contained Windows executable/package bundling Python, PySide6, modules, UI/styles and required resources, so end users do not need to install Python or dependencies themselves. Keep writable DB/config/cache files in suitable user-writable locations. Test in a fresh Windows VM: (1) app/installer-only with no CMS/database server, (2) DAZ Studio/CMS with its existing PostgreSQL service, and (3) MariaDB configuration. Verify first-run setup, settings persistence, archive scanning, thumbnails and that the app has no hidden dependency on the development machine.
>
> Only after installer-only mode and packaging-related architecture are settled should we do the broad audit/code cleanup and finalize the README. Preserve the existing DAZ CMS classification decisions and UI/theme fixes recorded earlier in this roadmap; do not restart the completed CMS investigation or invent product-specific taxonomy rules. Keep Main as the stable fallback.


## Decisions added 28 December 2026

See `ROADMAP_ADDENDUM.md` for the full current plan and copy/paste handover prompt. Key decisions:

- Immediate next step: user tests existing sections/tabs. If they are working, do only a small, safe code cleanup; defer the broad audit until after installer-only mode is complete and tested.
- Installer-only mode is a local installer-collection catalogue, not an installed-content tracker or proof of purchase. User's actual folders include `Clothing`, `Shaders`, and `Poses`, with nested folders such as `Clothing/A`, `Clothing/B`; recursive scanning must support these without treating arbitrary folder names as product types.
- Agreed separate installer-only database: `Product_catalogue.sqlite3`, alongside `catalogue.db` in the same configured catalogue folder. Inspect existing DB architecture before implementation; preserve CMS/PostgreSQL and optional MariaDB workflows.
- Later, investigate optional read-only DAZ account product-information import (no downloads/installations) only after the current catalogue work. Verify an officially supported authentication method and product-information interface first. Do not store passwords by default; if persistent credentials are necessary, use Windows-protected credential storage, not hashing a password that must be recovered for login.
- The user's future DIM-style program is a separate project responsible for account login, downloading and installing products.
- Keep changes on `Testing`; leave `Main` untouched until the user tests and approves.

## Session update — 30 December 2026

This section supersedes older “next session” instructions above where they conflict with the current status.

### Completed this session
- [x] Fixed Tags text/table interaction: a single click selects a product; a double-click opens its tag editor. The thumbnail view was already behaving correctly and was left unchanged.
- [x] Removed unused experimental UI file `ui/CatalogueTab_test.ui`; the active `ui/CatalogueTab.ui` remains.
- [x] Corrected stylesheet filenames in `ui/README.md` to `styles/Light.qss` and `styles/Dark.qss`.
- [x] Pulled the latest Testing changes locally and ran `python -m unittest discover -s tests -v`: all 11 tests passed.
- [x] Local Git status checked: Testing matches `origin/Testing`; only generated `__pycache__/` and `tests/__pycache__/` folders were untracked. These are disposable Python test caches, not source changes.
- [x] No changes made to Main.

### Database and DAZ CMS integration audit — focused fixes on Testing
- [x] Read-only source audit completed before changes; findings were reported before implementation.
- [x] Prevent installer-only startup preload, status checks and manual refresh from querying DAZ CMS.
- [x] Validate MariaDB port settings at the database connection boundary, including malformed values and the valid 1–65535 range.
- [x] Preserve manually managed tag-vocabulary entries when metadata storage opens, while continuing to remove unwanted legacy vocabulary entries.
- [x] Added regression tests for the above behaviours.
- [x] User pulled Testing and ran `python -m unittest discover -s tests -v` on 30 December 2026: all 17 tests passed in 1.067 seconds.
- [x] Changes remain on Testing; Main was not modified.
- [ ] Remaining architectural caveat: updates to the metadata sidecar and main catalogue tags are not atomic. No failure was observed; assess separately if future evidence shows a real consistency problem.
- [ ] Installer-only mode, main-catalogue SQLite architecture and packaging remain incomplete and must not be marked done by this audit.

### Prompt for resuming the next session

> We are continuing the DAZ 3D Content Catalogue in `MediaMetaDude/3D_Content_Catalogue`. Work on the `Testing` branch only; **do not modify Main**.
>
> First read the latest session update in `TODO_ROADMAP.md` and inspect the current Testing source. The Tags text-table interaction is fixed: single-click selects and double-click opens the tag editor. The unused `ui/CatalogueTab_test.ui` was removed, the UI README stylesheet paths were corrected, and all 11 tests passed locally after pulling the latest changes. My local branch was synced with `origin/Testing`; only generated Python `__pycache__` folders were untracked.
>
> **Immediate task: perform a read-only audit of database and DAZ CMS integration.** Inspect database connection setup and error handling, SQLite/MariaDB configuration and port validation, DAZ CMS connection and installation-status checks, refresh behaviour, and the boundaries between CMS data, the bundled read-only reference database, and user-managed tags.
>
> Report concrete findings and evidence before suggesting code changes. Do not guess, launch a broad refactor, or claim tests passed unless they were actually run. If a problem is confirmed, propose a small scoped fix and wait for the appropriate go-ahead before risky changes. Keep Main untouched; I will test changes myself.
>
> Other roadmap work remains pending as recorded. Installer-only mode and its SQLite architecture/packaging work have not been declared complete; do not mark them done as part of this audit.


## Session update — Settings save behaviour (30 December 2026)

- [x] Kept two separate Settings buttons with distinct responsibilities.
- [x] Renamed Test Database Connection to Save & Test DB. It saves only database connection options, and only after the candidate connection succeeds. A failed connection leaves the existing active connection and saved settings unchanged.
- [x] Save Settings now saves application preferences (theme, catalogue data source mode, installer root and other non-database preferences) without changing database connection options.
- [x] Made settings-file replacement atomic so a failed write does not truncate the previous settings file.
- [x] Added a visible-label fallback when the catalogue mode combo has no usable currentData(), addressing the reported case where Installer files only was displayed but cms_and_installers was written.
- [x] Added regression tests for the mode fallback, preference/database setting separation, and failed-connection safety.
- [ ] User to pull Testing, run python -m unittest discover -s tests -v, then manually verify theme preview/save/restart and catalogue mode persistence. Full content scanning is not needed for these checks.
- [ ] Do not mark the manual UI check complete until the user confirms it. Main remains untouched.


## Session update — 30 December 2026 (evening)

### Confirmed during this session
- [x] Catalogue data-source mode persistence manually tested: both “Installer files only” and “Installer files + DAZ CMS” survive closing and reopening the app.
- [x] Installer-only CMS-import guard manually tested: Full Import in installer-only mode correctly reports that DAZ CMS import is disabled in this mode.
- [x] Unit tests were run by the user after pulling Testing: `python -m unittest discover -s tests -v` — 23 tests passed.
- [x] HDRI classification investigated using DAZ product pages and the user's database. Dreamlight examples and the database indicate DAZ's categorisation varies by product/vendor (commonly Iray and Materials, sometimes Render Settings); no reliable standalone HDRI category has been established. **No code change required for now.**
- [x] Archive tracking/rescanning and the export/import settings workflow are user-reported as already tested; avoid repeating those checks without a specific reason.
- [x] Obsolete-thumbnail cleanup scenario is user-reported as tested: remove a product from DAZ, update the database, then use **Remove Obsolete Images**.
- [x] Readmes/documentation/product URL work is user-reported as implemented and tested; only reopen for a concrete defect.
- [x] No changes to Main.

### Still pending / next practical test
- [ ] Tag persistence after Full Import/full tag scan. User plans to back up the user-tags database, inspect the schema/representation of removed tags, edit a test product's user-tag data, then run a full scan/import and check whether removed tags return. **Back up first**; inspect how rejected CMS suggestions are represented before deleting rows, so the test does not erase the very evidence needed to prevent tags being re-added.
- [ ] Installer-only scanning and folder-derived classification remain the major implementation priority; the CMS-import guard is not the complete feature.
- [ ] Main-catalogue SQLite architecture and standalone Windows packaging remain outstanding.
- [ ] Continue to keep the changes scoped, inspect current code before edits, and do not ask the user to run full-content tests until the installer-only feature is ready for their main machine.

### Resume prompt for the next session

> Continue the DAZ 3D Content Catalogue project in `MediaMetaDude/3D_Content_Catalogue`, **Testing branch only**. Do not modify Main unless I explicitly approve it.
>
> First read the latest session update in `TODO_ROADMAP.md` and inspect the current Testing code before changing anything. Be cautious and evidence-led; I test changes manually, and do not claim tests passed unless they were actually run.
>
> **HDRI investigation is provisionally closed with no code change.** DAZ's categorisation varies by vendor/product; the user's Dreamlight examples and database review show products commonly under Iray and Materials, with some under Render Settings. Do not invent a new HDRI main Type from product names alone.
>
> Archive tracking/rescanning and the export/import settings workflow, obsolete-thumbnail cleanup (remove product, update DB, Remove Obsolete Images), and URL/docs work have been reported by me as tested/implemented. Do not make me repeat these tests without a concrete reason.
>
> Catalogue mode persistence was manually verified for both “Installer files only” and “Installer files + DAZ CMS”. Full Import in installer-only mode correctly blocks DAZ CMS import. I ran `python -m unittest discover -s tests -v`; 23 tests passed.
>
> A tag persistence test is still pending. I plan to back up the user-tags database, inspect its schema and how rejected CMS suggestions are recorded, edit a test product's user-tag data, then run a full scan/import to see whether deleted tags return. Do not guess table/column names or suggest a destructive query before inspecting the actual schema.
>
> Main remaining priority: complete installer-only scanning/classification from the configured installer archive folder hierarchy, with the archive root kept distinct from installed-content paths. The CMS import guard alone does not complete this feature. Then investigate the separate main-catalogue SQLite architecture (do not assume `metadata.sqlite3` is the main catalogue), preserve PostgreSQL/CMS and optional MariaDB support, and later do standalone Windows packaging/clean-VM tests. Do not ask for full-content testing until the feature is ready and I am back on my main machine.
>
> Keep Main untouched, avoid broad refactors, and update the roadmap with evidence rather than assumptions.


## Session update — 31 December 2026 (end-of-day handover)

### Confirmed today
- [x] The large product artwork folder scanner was tested by the user and **works**. It scans supported image files recursively and fills missing large-artwork assignments without overwriting existing large artwork or small thumbnails.
- [x] “Scan Installers” being blocked while **CMS Only** is selected is intentional and correct; do not treat that guard as a bug.
- [x] The catalogue mode setting persists across restart for “Installer files only” and “Installer files + DAZ CMS”; the installer-only guard prevents CMS import. This confirms the guard, **not completion of the full installer-only feature**.
- [ ] User plans to adjust a few UI files directly, including removing a redundant Edit button from a page where the product panel already has its own Edit button. Wait for the user to finish those UI edits before inspecting layout behaviour or editing the same UI files.

### Next session — focused fixes, inspect first
1. [ ] **Remove/Delete Product button does not work.** Trace the UI signal/slot, selected-product identity, confirmation flow, database deletion path and subsequent table/detail refresh. Establish the failure with code evidence before changing it. Check whether “Remove” and “Delete” represent the same intended action or different behaviours; do not assume.
2. [ ] **Lilith is moving into neighbouring territory.** Investigate the reported UI/layout movement after the user's UI-file edits are ready. Identify the exact widget/page, what moves, and the resize/layout conditions. Inspect the relevant .ui layout, size policies, stretch factors and any runtime geometry changes. Do not guess which widget is at fault or make broad layout changes.
3. [ ] **Large Artwork Scan results dialog readability.** The scanner works, but the results/information box should be larger and handle long directory paths and filenames better. Inspect the current dialog implementation; prefer a suitably sized/resizable results dialog with readable, selectable text if needed. Preserve the existing matching rules and do not alter thumbnail assignments.
4. [ ] **Installer-only status clarification.** The CMS import block and mode persistence are verified, but installer-only scanning/classification from the configured installer archive folder hierarchy remains incomplete in the roadmap. Do not mark the full feature complete just because CMS scanning/import is blocked. Continue to keep the installer archive root separate from installed-content paths.
5. [ ] After any code change, report the exact files and behaviour changed. Add or update focused tests where practical, but do not claim tests passed unless actually run. The user will perform manual UI testing.

### Working rules
- Work on `Testing` only. **Do not modify Main** unless the user explicitly authorises it.
- The user is adjusting some UI files; avoid overwriting those edits. Inspect current branch/files and the user's changes before editing.
- Be cautious and evidence-led: reproduce/trace the issue before proposing a fix, keep changes small, and let the user test.
- Keep the artwork scanner's existing behaviour: supported image formats include JPG/JPEG, PNG, WebP, BMP, GIF, TIF/TIFF; match by product ID or normalized exact product name; fill only missing `detail_image_path`; never overwrite `thumbnail_path` or existing large-artwork assignments.
- No broad refactor or unrelated cleanup during these focused fixes.

### Copy/paste prompt for tomorrow

> Continue the DAZ 3D Content Catalogue project in `MediaMetaDude/3D_Content_Catalogue`, working on the `Testing` branch only. **Do not modify Main.**
>
> First read the latest session update and the relevant roadmap sections in `TODO_ROADMAP.md`, then inspect the current Testing code and UI files before making changes. I am adjusting a few UI files myself, including removing a redundant Edit button; do not overwrite those changes.
>
> **First priority: fix the Remove/Delete Product button.** Trace its signal/slot, selected product, confirmation, database operation and UI refresh. Establish why it fails from the code/evidence before changing anything. Do not assume Remove and Delete are interchangeable without checking intended behaviour.
>
> **Second priority: investigate Lilith's UI territorial invasion.** A widget/layout is moving into another area's space. Once my UI-file edits are ready, identify the exact page/widget and reproduce the movement. Inspect layouts, size policies, stretch factors and any runtime geometry changes. Do not guess or apply a broad layout fix.
>
> **Third priority: enlarge/improve the Large Artwork Scan results dialog** so long paths and filenames are readable. The scanner itself has been tested by me and works. Preserve matching behaviour: scan supported image formats recursively, match product IDs or normalized exact names, fill only missing `detail_image_path`, and never overwrite small `thumbnail_path` values or existing large-artwork assignments.
>
> Keep the mode distinction clear: selecting **CMS Only** and being prevented from scanning/importing installer files is intentional. The installer-only CMS-import guard and mode persistence are confirmed working, but the complete installer-only feature is not done; folder-derived Type/subtype, Browse by Type/filter integration and independence from CMS still remain outstanding.
>
> Make small, evidence-led changes only. Tell me which files/logic you intend to change and why; I do the manual testing. Do not claim tests passed unless you ran them. Preserve my UI edits, avoid broad cleanup, and leave Main untouched.

## Session update — 1 January 2027 (end-of-day handover)

### Confirmed today
- [x] Fixed the Installer Scan crash caused by trying to assign values into read-only `sqlite3.Row` objects. The scan's SQL updates were already being written; the invalid in-memory row mutations were removed from the Full Scan and Update Scan paths.
- [x] User confirmed the installer scan now completes successfully.
- [x] User confirmed all products now have thumbnails in the Catalogue after the installer scan fixes. This addresses the immediate missing-thumbnail display problem.
- [ ] Thumbnail Cache's “unusable images” count: the Catalogue thumbnails now appear, but the latest count/result has not been separately confirmed. Check only if needed after the next clean-database test.
- [ ] **Lilith still moves/jumps when sorting by name/store/vendor**, as seen previously. The user suspects this is related to sorting by name/store/vendor. Do not assume the root cause or start changing sort logic yet.

### Tomorrow's priority: Installer files only
1. [ ] Continue with **Installer files only** mode first. Inspect the current Testing branch and roadmap before editing; make the smallest evidence-led changes needed to complete the mode.
2. [ ] Keep installer archive scanning and product identity generic. Manifests provide product name and store product number/SKU; do not hard-code DAZ/IM prefixes or assume every store uses a particular prefix.
3. [ ] Verify that installer-only operation does not depend on DAZ CMS and that folder-derived classification/filtering and the separate SQLite catalogue design are handled in the planned order. Do not treat the existing CMS-import guard as completion of installer-only mode.
4. [ ] User will test on their own machine. Do not ask for broad full-library testing until the implementation is ready.
5. [ ] If Lilith exhibits the same movement in **Installer files only mode with a clean database**, investigate the sorting/display issue then. Trace how the result rows are sorted and re-rendered across name/store/vendor sorting; establish whether the product row/identity or its image/detail association changes before making a fix. If it does not recur in that clean test, record that result and do not pursue speculative changes.
6. [ ] Do not make unrelated changes to Advanced Search, Browse by Type, Add Product, Stores, Settings, DAZ CMS, Thumbnail Cache or Tags while they are behaving universally and are not implicated by evidence.

### Working rules
- Work on `Testing` only. **Do not modify Main** without the user's explicit approval.
- Inspect the current code and relevant tests before editing; do not guess or jump to a fix.
- The user performs manual testing. Do not claim a test passed unless its result was actually reported.
- Keep changes narrow and update this roadmap with observed results.

### Copy/paste prompt for tomorrow

> Continue the **DAZ 3D Content Catalogue** project in `MediaMetaDude/3D_Content_Catalogue`, on the `Testing` branch only. **Do not modify Main.**
>
> First read the latest section of `TODO_ROADMAP.md` and inspect the current Testing code before changing anything. Be evidence-led and make focused changes; I do the manual testing.
>
> **Today's installer-scan fix is confirmed by me:** the scan was crashing because code attempted to assign into read-only `sqlite3.Row` objects. That invalid mutation was removed, the scan now completes, and all Catalogue products now have thumbnails. Do not undo or broadly refactor these fixes. I have not separately confirmed the latest Thumbnail Cache “unusable images” count.
>
> **Main priority: finish Installer files only mode.** The CMS-import guard alone is not the full feature. Inspect the current implementation and continue the planned work for scanning the installer collection, product identity, folder-derived Type/subtype and filters, and the independent SQLite catalogue architecture in the agreed order. Manifest files contain the store product number/SKU and product name. Match these generically; do not hard-code DAZ or IM prefixes or assume one store's prefix applies to others. Keep installer archive paths distinct from installed-content paths and preserve existing product records during rescans.
>
> **Lilith is still jumping/moving when sorting by name/store/vendor.** I suspect it is related to sorting, but the cause is not proven. Do not start speculative sorting changes. First test Installer files only with a clean database; if Lilith does the same there, trace the sort and result-rendering path to find exactly what changes. If it does not recur, record that evidence instead of guessing.
>
> Leave Advanced Search, Browse by Type, Add Product, Stores, Settings, DAZ CMS, Thumbnail Cache and Tags alone unless concrete evidence shows one is involved. Keep changes small, tell me what you changed and why, and do not claim tests passed unless they were actually run. Main stays untouched until I explicitly approve changes there.


## Session update — 2 January 2027 (Settings and page redesign)

### Agreed redesign
- Settings uses SQLite only; remove the MariaDB selector/connection fields and Save & Test DB button.
- Remove the Data Sources selector: DAZ CMS import and installer discovery are separate workflows and can both be used.
- DAZ CMS Import is for connection settings only: host/database/schema/username/password use verified defaults; only the port is editable. Keep Save and Test Connection. Move Import and Update actions to Daz CMS Installs and remove the product report panel from the import page.
- Daz CMS Installs is the installation tracker: remove Add Product/Delete Selected and the permanent product details panel. Double-clicking a thumbnail opens the in-app product page.
- Product Catalogue owns Add Product, Delete Selected, Sort By Name, Sort By Vendor and Sort By Store, and retains the product details panel.
- Scan Installers discovers products from installer metadata and adds/enriches records in Product Catalogue. It must not query CMS installation status or require an image to exist. Missing artwork is handled separately.
- Thumbnail Cache retains Build/Update Cache. Move Scan Folder for Large Product Artwork into that action row and explain the filename-matching requirement. Hide the obsolete Remove Obsolete Cache Images control.
- Edit Product has one Generate URL action. Generating does not save; Save Product stores the URL with the rest of the product record.
- Keep manual Installed / Not Installed marking as an optional fallback for users who do not track installation through CMS. A valid DIM manifest takes precedence; otherwise a manual status can classify the product.
- Tags page remains unchanged.

### Changes staged on Testing in this pass
- [x] Fixed the saved-theme migration that was forcing both Light and Dark preferences to Dark.
- [x] Reworked Settings UI to expose only theme and SQLite path, plus existing export/import controls.
- [x] Moved product-management and sorting controls to Product Catalogue; moved CMS Import/Update controls to Daz CMS Installs.
- [x] Changed installer scan buttons to call the existing installer metadata importer rather than the artwork-matching scan.
- [x] Simplified the DAZ CMS connection page and hid its old product report table.
- [x] Moved the large-artwork scan button into the thumbnail-cache action row and added instructions.
- [x] Changed Edit Product URL handling so only Generate URL is exposed and Save Product persists the field.
- [ ] User to pull Testing and run unit tests plus manual UI checks. No application/unit tests have been run by the assistant; XML tag structure and Python delimiter balance were checked, but those are not substitutes for running the app.
- [x] Removed the untested MariaDB backend, first-run database selector, startup fallback, and PyMySQL dependency. Legacy MariaDB settings are ignored in memory and removed from the settings file the next time settings are saved. Removed the old installer-to-artwork matching scanner; the Scan Installers buttons now use installer metadata import.
- [ ] Confirm no other UI code still expects removed Settings widgets; verify the in-app product page opens from CMS-install thumbnails; review tests that assumed mutually exclusive CMS/installer modes.

## Session update — 2 January 2027 (store metadata and test-folder restoration)

### Confirmed in this session
- [x] Fixed DIM manifest discovery so product store/product-number metadata can be read from manifests even when the store is not yet configured in the Stores table. Testing commit: `c772ff68da8205b6dab6f2210454d1d1f905a54d`.
- [x] Added store-prefix backfill during refresh so missing prefixes are restored from unambiguous store-name mappings without overwriting an existing prefix. Testing commit: `1dc238736b62c00f1c3360139fdb0524a95e96bd`.
- [x] User tested with a fresh database: installed products appeared, then Stores were restored and Refresh brought the store prefixes back. User reports the result is working.
- [x] Restored the eight original files in `tests/` on Testing after temporarily removing them while investigating the bytecode-cache concern. The folder contains `sitecustomize.py` and seven regression test modules. The original file contents were retrieved from the preceding commits and restored.
- [x] Kept all changes on Testing; Main remains untouched.

### Bytecode-cache concern
- [ ] User observed `__pycache__\\main.cpython-315.pyc` after launching the app by double-clicking `main.py`. The folder stopped reappearing during a short test after `tests/` was removed, but this does not prove the tests folder caused it.
- [ ] User's practical preference: keep the regression tests, manually delete `__pycache__` if it reappears, and investigate if cache files return during ordinary app use. Do not assume every missed code update is caused by bytecode caching; verify the source file, launch path and import path if it recurs.
- [ ] Do not remove the tests again just to avoid cache files. Do not claim the tests have been executed as part of their restoration.

### Working status / next session
- The user reports the app is now simpler and easier to use after the current UI/workflow changes. Continue from the current Testing branch and the next issue the user identifies; do not reopen resolved work without concrete evidence.
- User has been working for about four hours and is taking a lunch break. Keep the next session focused and continue only when the user returns.
- Preserve the standing rules: user performs manual testing; inspect current code before changing it; make small evidence-led changes; report exactly what changed; do not claim tests passed unless they were run; never modify Main without explicit approval.

### Copy/paste prompt for the next chat

> Continue the **DAZ 3D Content Catalogue** project in `MediaMetaDude/3D_Content_Catalogue`, working on the **Testing** branch only. **Do not modify Main** unless I explicitly approve it.
>
> First read the latest session update in `TODO_ROADMAP.md` and inspect the current Testing branch/code before making changes. We have just spent about four hours simplifying the app and fixing issues; the app is now easier to use. I am taking a break and will tell you the next issue when I return.
>
> **Confirmed store fix:** DIM manifest discovery now works independently of configured Stores entries (commit `c772ff68da8205b6dab6f2210454d1d1f905a54d`), and Refresh backfills missing store prefixes from unambiguous store-name mappings without overwriting existing prefixes (commit `1dc238736b62c00f1c3360139fdb0524a95e96bd`). I tested with a fresh database: products appeared, then after restoring Stores, Refresh restored the prefixes. Do not undo or rework this unless a concrete regression appears.
>
> The original eight files in `tests/` have been restored on Testing. Keep them. They were restored from their prior committed contents, but the test suite has **not** been run as part of this restoration.
>
> We also investigated `__pycache__\\main.cpython-315.pyc`. The folder stopped reappearing during a short run after `tests/` was temporarily removed, but we have not proven that the tests caused it. My practical plan is to delete `__pycache__` manually if it appears again. If it returns during normal app use, investigate the actual cause; do not guess, and do not assume every missed code update is a cache problem.
>
> Make changes only after I describe the next issue. Be cautious and evidence-led: inspect the relevant code first, explain the intended focused change, preserve unrelated working features and any UI edits, and do not claim tests passed unless you actually ran them. I do the manual testing. Keep Main untouched.
