# Editing the catalogue interface

The catalogue uses Qt Designer `.ui` files for layouts. The Python code loads these files at runtime, so **do not convert them to Python files**.

## Open a form for editing

1. Open a terminal in the project folder.
2. Start Qt Designer (with a PySide6 tools installation, the command is commonly `pyside6-designer`).
3. Open the `.ui` file you want to edit.
4. Change layout, spacing, sizes, labels, fonts, and widget properties.
5. Save the file in this `ui` folder, keeping its existing filename.
6. Run the catalogue and check the screen in both Light and Dark themes.

If the Designer command is not available, check that the project's PySide6 tools are installed in the same Python environment used to run the app.

## Current forms

- `MainWindow.ui` — the main window shell, tab container, shared heading and status label.
- `CatalogueTab.ui` — catalogue search, product table, and product actions.
- `AdvancedSearchTab.ui` — advanced search fields and results table.
- `BrowseByTypeTab.ui` — category selection and browse results table.
- `SettingsTab.ui` — appearance, database connection, backup, and import/export controls.
- `ProductDialog.ui` — Add/Edit Product form.
- `ProductDetailsDialog.ui` — full product information page.
- `ProductDetailsPanel.ui` — compact details panel beside the catalogue results.
- `CMSImportTab.ui` — DAZ CMS connection settings, import actions, status and report table.
- `StoreTab.ui` — store names, product-ID prefixes, and the Stores table.
- `InstallerMatchingTab.ui` — installer folder, scan actions, status, and installer-match report.
- `ThumbnailCacheTab.ui` — thumbnail cache update/cleanup actions, progress, and status.

The catalogue, advanced-search, browse-by-type, and settings tabs are loaded from separate forms. The text/thumbnail selectors, result stacks, thumbnail-grid placeholders, and catalogue toolbar actions are also defined in Designer rather than constructed in Python. Stores, CMS Import, Installer Matching, and Thumbnail Cache each have their own forms. Python replaces the main-window placeholders and connects the existing database, scanner, cache, and view behaviour.

## Important: preserve object names

Object names are the link between the form and the Python behaviour. You can freely change most visual properties and layout, but **do not rename or delete existing widgets** unless the corresponding Python code is updated too.

For example, the product details page uses names such as `productPageName`, `productPageImage`, `productPageMetadata`, and `copyProductDetailsButton`. The catalogue side panel similarly relies on names such as `productDetailsTitle`, `productDetailsImage`, and `productDetailsPageButton`.

The `.ui` file controls the layout and the widgets' default properties. Python still supplies data, handles database operations, and connects buttons and signals.

## Theme styling

Shared Light and Dark styling lives in:

- `styles/Light.qss`
- `styles/Dark.qss`

Prefer editing these theme files for colours, borders, corner radii, and shared styling. Some object-specific rules use the widget object names, so those names need to stay consistent. If a widget's inline `styleSheet` property is set in Designer, it may override or compete with the theme rules; remove inline styling when you want the shared theme to control it.

## Safe editing workflow

1. Make one screen/layout change at a time. Each main tab now has its own file, so edit that file instead of the main-window shell.
2. Save the `.ui` file.
3. Launch the app and test the affected screen and its main buttons.
4. Check both themes and a reasonably small window size.
5. If a widget disappears or a button stops working, first check whether its object name changed.

## Adding or removing controls

- Use the Object Inspector to select the widget you want to remove, then use Designer's **Remove** action. You normally do not need to break the whole layout.
- To add a control, drag it from the Widget Box into the correct layout; the layout will position it for you.
- Keep the existing object name for controls whose behaviour you want to retain. Renaming a widget does not automatically update the Python code.
- The catalogue toolbar's `refreshInstallationStatusButton` and `productDetailsToggleButton` are optional: if you remove either from `CatalogueTab.ui`, the application skips its connection. Most action buttons elsewhere are still expected by their current Python handlers, so treat those as required until their handler has been made optional too.

Keep application logic in Python; use Designer for the visual structure. This makes future layout adjustments much easier without turning the main Python file into an even larger UI builder.
