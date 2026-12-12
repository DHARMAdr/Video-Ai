# Why Chrome says "dangerous file", and how to fix it

**Why it happens.** Chrome (Safe Browsing) and Windows (SmartScreen) warn about any program file that is
(1) not digitally signed and (2) new, so few people have downloaded it. A fresh build from GitHub is both.
It does NOT mean it has a virus. The build checks the app before it is released (self-test, voice test,
AI-engine test).

## What the project already does (v0.21)
- Every file now has the version in its name: `ShortsForge-v0.21.0-Setup.exe`, `ShortsForge-v0.21.0-Windows.zip`.
- Every build is published on the repo's **Releases** page (a plain download, not a zip inside a zip).
- `SHA256SUMS.txt` is published next to the files, so you can prove a download was not changed:
  `certutil -hashfile ShortsForge-v0.21.0-Setup.exe SHA256` and compare the line.
- The installer carries a publisher name and version information.

## What you can do today (free)
1. In Chrome open the downloads list, click the three dots next to the file, choose **Keep**, then **Keep anyway**.
   Or download with Microsoft Edge, or use the **Windows zip** (portable) instead of the Setup file.
2. If Windows SmartScreen appears when you run it: **More info** -> **Run anyway**.
3. Report it as a false alarm (this teaches the filters and helps all users):
   - Google: https://safebrowsing.google.com/safebrowsing/report_error/ (give the download link)
   - Microsoft: https://www.microsoft.com/wdsi/filesubmission (choose "Software developer")

## The real fix: sign the program
Signing proves who made the file. SmartScreen then learns the publisher, and the warning goes away over time.
- **Paid certificate** (about 100-400 USD a year): buy an OV or EV code-signing certificate, export it as a `.pfx` file.
  An EV certificate removes the SmartScreen warning at once; an OV one needs some downloads first.
- **Free for open-source**: SignPath Foundation (https://signpath.org) signs open-source projects for free if the repo is
  public and has an OSI open-source licence (add a LICENSE file first).
- **Microsoft Trusted Signing**: cheap, but identity checks are limited to some countries; check if yours is included.

To turn signing on in the build you only add two GitHub **secrets** (Settings -> Secrets and variables -> Actions):
- `SIGN_PFX_BASE64`: your .pfx file turned into text (PowerShell: `[Convert]::ToBase64String([IO.File]::ReadAllBytes("cert.pfx"))`)
- `SIGN_PFX_PASSWORD`: the password of the .pfx
The build then signs `ShortsForge.exe` and the Setup file by itself. Without the secrets that step is skipped.

A self-made ("self-signed") certificate does NOT help: Chrome and Windows do not trust it.
