# Experimental Windows Forms UI

This folder is a **visual-design experiment only**. It does not replace or modify the existing PySide6 application, its database code, or the existing `ui/` folder.

## Open it in Visual Studio Community

1. Install Visual Studio Community with the **.NET desktop development** workload.
2. Open `3DContentCatalogue.WinUI.csproj` from this folder.
3. In Solution Explorer, right-click `MainForm.cs` and choose **View Designer**.
4. Try moving/resizing controls and changing their properties. Save your changes.
5. Run the project to preview the mock-up.

The project targets .NET 10 for Windows Forms. If your Visual Studio installation does not have the .NET 10 SDK, install that SDK or change the target framework to an installed supported Windows target.

## What's implemented

- A sample main window with Catalogue, Advanced Search, Browse by Type, Add Product, Stores, Settings and CMS Import tabs.
- Representative search controls, product table, product-details panel, store list and CMS connection fields.
- Standard WinForms controls intended to let you compare the designer experience with Qt Designer.

## Important limitations

This is **not connected to the Python application or its database**. Buttons and fields are visual samples; product data is illustrative. No existing Qt files have been removed or changed. The prototype is deliberately isolated so it can be explored and discarded without affecting the working app.
