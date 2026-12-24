# 3D Content Catalogue — TODO & Roadmap

**Working branch:** Testing  
**Stability rule:** keep Main as the known-good fallback. Test changes on Testing; merge to Main only after the user has tested them and confirmed they work.

Status labels: **DONE** = implemented and previously checked; **TESTING** = implemented but needs hands-on verification; **IN PROGRESS** = partial implementation; **TODO** = not yet completed or status needs confirming.

## Six agreed priorities

### 1. Product classification, Browse by Type, filtering and sorting — IN PROGRESS
- [x] Initial Browse by Type UI pass: main-type selector, subtype selector, free-text search, Clear button.
- [x] Search can match product name, creator, store, product ID, category and existing tags.
- [x] Existing text/table and thumbnail result views remain in use.
- [ ] User to test the latest UI on Testing with newly acquired products.
- [x] Add a fixed, curated 12-item main-type list and curated subtype choices in `main.py`; subtype choices no longer come from arbitrary catalogue tags.
- [x] Make subtype choices depend on the selected main type; keep product matching limited to curated category/tag labels and aliases, never product titles or archive filenames.
- [ ] Fix Browse by Type subtype filtering: a product tagged `Alley` appears in a free-text search when no subtype is selected, but disappears when a subtype such as Exteriors is selected. Review how descriptive tags map to curated subtypes (e.g. Alley → Exteriors) without making matching overly broad.
- [ ] Investigate why the Browse by Type table's Type column displays `_Daz` instead of the same product type/category wording used elsewhere; confirm the correct field and standardise the column.
- [ ] Validate and refine the subtype hierarchy against the decisions already recorded from the DAZ CMS review; do not repeat the CMS investigation or invent new taxonomy items.
- [ ] Keep categories specific (e.g. Dress, Pants, Hair, HDRI, Body Morph); do not create a generic Wardrobe category.
- [ ] Keep renderer compatibility, Genesis generation, coverage, and use-case flags such as “Ready to Render” as attributes/tags where appropriate, not as product types.
- [ ] Review how multi-category products should be represented and ensure counts/results behave correctly.

### 2. Archive tracking, rescanning and missing/moved files — TODO / VERIFY
- [ ] Verify archive paths persist correctly after restart and after catalogue backup/restore.
- [ ] Test rescanning when files are added, removed, moved or renamed.
- [ ] Make missing or moved archives easy to identify without silently discarding records.
- [ ] Confirm archive counts and product associations stay correct for products with multiple archives.

### 3. Searchable tags and personal notes — IN PROGRESS
- [x] Existing tags are searchable in the main catalogue and the new Browse by Type search.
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

## Other implementation and regression checks

### Completed or previously checked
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

1. Fix confirmed UI/import issues: compressed tables on non-Catalogue tabs, SQL port control sizing on the DAZ CMS Import tab, and excluding `LOCAL USER` from CMS product imports.
2. Fix Browse by Type subtype matching so relevant tags (e.g. `Alley`) can place a product under Exteriors; correct the `_Daz` Type-column display.
3. Update the Tags field label/placeholder to `Tags` / `e.g. Sky, Cloud, Ground` (user may edit this wording directly in the UI file); keep parsing tolerant of both comma-spacing styles.
4. Re-test Browse by Type using both free-text searches and selected subtypes, in text and thumbnail modes.
5. Continue with the remaining curated taxonomy and regression tasks; only consider merging to Main after the user tests and approves.

---

## Session handover prompt

Copy/paste this at the start of the next session:

> We are continuing the **DAZ 3D Content Catalogue** project in MediaMetaDude/3D_Content_Catalogue. Work on the **Testing** branch only; keep **Main** as the stable fallback and do not merge until I have tested the changes.
>
> First, read TODO_ROADMAP.md on Testing and check the current branch files before changing anything. The latest Browse by Type first pass added a free-text search field, a main-type selector, a subtype selector and Clear. Search matches name, creator, store, product ID, category and existing tags. The latest Testing update replaces the temporary dynamic category/tag dropdowns with the fixed curated main-type list and a curated main-type-specific subtype list. Product matching uses curated category/tag aliases; the implementation still needs hands-on validation and refinement. In my latest test, searching for `Alley` finds the product when no subtype is selected, but selecting a subtype causes it to disappear. Fix this mapping/filter interaction (e.g. `Alley` should be recognised as an exterior-related tag where appropriate), without making taxonomy matching too broad.
>
> Our next major task is to implement the curated, DAZ-informed product taxonomy and connect it to Browse by Type. Use the CMS findings recorded in TODO_ROADMAP.md. Categories should describe what a product is; tags/attributes should describe details such as Genesis generation, renderer compatibility, pose action, body region or “Ready to Render”. Do not infer tags from .duf/.ds* extensions, do not import vendor_words wholesale, do not create a generic Wardrobe category, keep HDRI separate from Lights, merge Shaders/Shader Sets, treat Layered-Image as a material method, and treat Morph Apply/Remove as operations rather than categories.
>
> Other confirmed follow-up issues from the latest CMS test: tables on tabs other than Catalogue appear squashed/compressed; the DAZ CMS import must ignore the catch-all `LOCAL USER` folder/category; the Browse by Type table shows `_Daz` in its Type column instead of the Product Type/Category wording used elsewhere; and the SQL port input on the DAZ CMS Import tab needs the same graphical sizing fix already applied to the MariaDB port control in Settings. Update the Tags field hint to label `Tags` with placeholder example `e.g. Sky, Cloud, Ground`; the user may make that small UI wording change directly. Both comma-spacing styles must remain accepted by the parser.
>
> Preserve the existing text and thumbnail views, keep changes focused, verify code and UI files together, and report exactly what changed and what still needs me to test. Also remember the remaining regression checks in the roadmap, especially archive/backup behaviour.
