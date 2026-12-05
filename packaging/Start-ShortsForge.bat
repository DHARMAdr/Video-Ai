@echo off
rem Start ShortsForge from the unzipped (portable) folder.
rem WHY: files from a downloaded zip carry a hidden "from the internet" tag that can stop the app window
rem      from opening. This line removes the tag from every file here, then starts the app.
powershell -NoProfile -ExecutionPolicy Bypass -Command "Get-ChildItem -LiteralPath '%~dp0' -Recurse -File | Unblock-File" >nul 2>&1
start "" "%~dp0ShortsForge.exe"
