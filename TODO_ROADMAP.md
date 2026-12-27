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

### 2. Archive tracking, rescanning and missing/moved files — TODO / VERIFY
- [ ] Verify archive paths persist correctly after restart and after catalogue backup/restore.
- [ ] Test rescanning when files are added, removed, moved or renamed.
- [ ] Make missing or moved archives easy to identify without silently discarding records.
- [ ] Confirm archive counts and product associations stay correct for products with multiple archives.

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
- [ ] Verify cache update/cleanup against real products and after products are deleted or their artwork changes.
- [ ] Investigate products without usable thumbnails; latest reported cache run had 203 products without usable thumbnails out of 3,303 checked.
- [ ] Confirm newly acquired products can be matched to suitable artwork without assigning DAZ Runtime/Support images as product artwork.

### 6. Readmes, documentation and original product pages — IN PROGRESS
- [x] Product URL actions are grouped on Edit Product: Check / Make URL, Test URL, Save URL.
- [x] View Product displays the saved URL and its status read-only.
- [x] Initial URL checks were tried with DAZ, RenderHub, Renderosity and Renderotica.
- [ ] Continue testing URL generation and validation against real products; removed products and 404s must remain possible outcomes, not be treated as proof that URL generation is broken.
- [ ] Keep generated URLs explicitly fallible and let the user review them before saving.
- [ ] Decide how readme/documentation files and original product-page links should be surfaced from product details.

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
- Keep HDRI distinct from Lights.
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

## Session handover prompt

Copy/paste this at the start of the next session:

> We are continuing the **DAZ 3D Content Catalogue** project in MediaMetaDude/3D_Content_Catalogue. Work on the **Testing** branch only; keep **Main** as the stable fallback and do not merge until I have tested the changes.
>
> First, read TODO_ROADMAP.md on Testing and check the current branch files before changing anything. Work on Testing only; keep Main untouched until I have tested and approved changes.
>
> **Important current status:** product-specific Default Load classification tuning remains paused until I have access to the full database, installed product files and thumbnails. Browse by Type now uses cached CMS category paths and maps the top-level Wardrobe label to Clothing for display only. Test these category/subcategory filters without inventing product-specific rules. The existing CMS investigation is already done.
>
> Recent metadata/classification changes on Testing moved classification logic into `metadata/classification.py`, stored DAZ CMS metadata in the app database, and adjusted Default Load-based primary classification and Browse by Type filtering. An HDRI detection check caused `NameError: re is not defined`; the regex dependency was removed and I reported that the app looked better. Once the full DB/files/thumbnails are available, check whether HDRI is offered as its own type/subtype and verify Cameras results against actual camera presets, environments, props and scenes. Do not guess or restart the CMS investigation.
>
> Once I have the full DB/files/thumbnails again, use the existing DAZ CMS findings recorded in TODO_ROADMAP.md to validate and finish the curated, DAZ-informed product taxonomy and Browse by Type. Categories should describe what a product is; tags/attributes should describe details such as Genesis generation, renderer compatibility, pose action, body region or “Ready to Render”. Do not infer tags from .duf/.ds* extensions, do not import vendor_words wholesale, do not create a generic Wardrobe category, keep HDRI separate from Lights, merge Shaders/Shader Sets, treat Layered-Image as a material method, and treat Morph Apply/Remove as operations rather than categories.
>
> Recent QSS work: `styles/Elegant Grey.qss` was updated to improve button and QLabel contrast (commit `fe451cbebe3587196122eb1fb9c3dd58ea2b77b6`); test the Catalogue product panel, buttons and “No thumbnail available” message. `styles/Light Grey.qss` selected-text contrast was improved (commit `57556aa2407992b6565bf61601c484ffcefbd41f`). Other themes were largely left unchanged.
>
> Other confirmed follow-up issues from the latest CMS test: tables on tabs other than Catalogue appear squashed/compressed; the DAZ CMS import must ignore the catch-all `LOCAL USER` folder/category; the Browse by Type table shows `_Daz` in its Type column instead of the Product Type/Category wording used elsewhere; and the SQL port input on the DAZ CMS Import tab needs the same graphical sizing fix already applied to the MariaDB port control in Settings. Update the Tags field hint to label `Tags` with placeholder example `e.g. Sky, Cloud, Ground`; the user may make that small UI wording change directly. Both comma-spacing styles must remain accepted by the parser.
>
> Preserve the existing text and thumbnail views, keep changes focused, verify code and UI files together, and report exactly what changed and what still needs me to test. Also remember the remaining regression checks in the roadmap, especially archive/backup behaviour.
