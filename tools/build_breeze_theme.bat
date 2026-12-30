@echo off
setlocal
rem Build optional BreezeStyleSheets resources for the catalogue's PySide6/Qt6 runtime.
rem Existing catalogue themes remain available if this step is skipped.

set "ROOT=%~dp0.."
for %%I in ("%ROOT%") do set "ROOT=%%~fI"
set "BUILD=%TEMP%\BreezeStyleSheets-build"

where git >nul 2>nul
if errorlevel 1 (
    echo ERROR: Git is required to download BreezeStyleSheets.
    echo Install Git for Windows, then run this script again.
    pause
    exit /b 1
)

where python >nul 2>nul
if errorlevel 1 (
    echo ERROR: Python was not found on PATH.
    echo Run this script from a terminal where your catalogue Python environment is available.
    pause
    exit /b 1
)

if not exist "%ROOT%\styles" mkdir "%ROOT%\styles"
if exist "%BUILD%" rmdir /s /q "%BUILD%"

echo Downloading BreezeStyleSheets source...
git clone --depth 1 https://github.com/Alexhuszagh/BreezeStyleSheets.git "%BUILD%"
if errorlevel 1 (
    echo ERROR: Could not download BreezeStyleSheets.
    exit /b 1
)

echo Compiling Breeze Light and Breeze Dark resources with PySide6...
python "%BUILD%\configure.py" --styles light-blue dark-blue --qt-framework pyside6 --resource "%BUILD%\dist\styles\breeze.qrc" --compiled-resource "%ROOT%\styles\breeze_pyside6.py"
if errorlevel 1 (
    echo ERROR: Breeze resource compilation failed.
    echo Check that PySide6 is installed and pyside6-rcc is available.
    exit /b 1
)

if not exist "%ROOT%\styles\breeze_pyside6.py" (
    echo ERROR: The resource compiler did not create breeze_pyside6.py.
    exit /b 1
)

echo.
echo Breeze resources built successfully.
echo Restart the catalogue and select Breeze Light or Breeze Dark in Settings.
echo The original catalogue themes have not been removed.
exit /b 0
