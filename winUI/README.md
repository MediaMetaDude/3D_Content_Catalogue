# 3D Content Catalogue — WinForms UI experiment

This folder is an **experimental visual mock-up only**. It is separate from the PySide6 application and is not connected to the catalogue database or Python logic.

## Open in Visual Studio Community

1. Install the **.NET desktop development** workload in Visual Studio Installer.
2. Open `3DContentCatalogue.WinUI.csproj`.
3. In Solution Explorer, right-click `MainForm.cs` and choose **View Designer**.
4. Move or resize controls, edit their properties, and save.
5. Run the project to preview the mock-up.

The project currently targets `.NET 10` on Windows. Install the .NET 10 SDK if Visual Studio reports that the target framework is unavailable; alternatively, change the target framework to a Windows .NET version installed on your machine.

The form is intentionally written with explicit controls in `MainForm.Designer.cs`; it avoids loops and helper methods there so the Visual Studio designer has a better chance of parsing it. If the designer rewrites that file, let Visual Studio manage it through the visual designer where possible.
