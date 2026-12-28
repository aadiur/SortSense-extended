# SortSense — Installation & Testing Instructions

## Quick Install (Windows 10/11 x64)

1. Download [`SortSense-Setup.exe`](https://github.com/aadiur/SortSense-extended/releases/latest/download/SortSense-Setup.exe) (or pick it from the [latest release](https://github.com/aadiur/SortSense-extended/releases/latest))
2. Double-click to install (no admin rights needed; installs to `%LOCALAPPDATA%\Programs\SortSense`)
3. If Windows says it does not recognize the app, choose **More info → Run anyway**
4. Launch from **Start Menu → SortSense** or the Desktop shortcut

## Quick Install (Ubuntu 22.04 or newer)

1. Download [`SortSense.deb`](https://github.com/aadiur/SortSense-extended/releases/latest/download/SortSense.deb)
2. Open it with the app installer, or run `sudo apt install ./SortSense.deb`
3. Launch **SortSense** from the applications menu

---

## First Run

1. SortSense opens with a short animation. On the first launch it leads to a welcome page; click **Get started**.
2. Go to **Preferences** → set your watched folders (default: `Downloads`).
3. Files that fit none of your folders go to `Documents\Sorted`. Changes are saved as you make them.
4. Drop or save a file in the watched folder. Recognized documents are renamed and filed within a few seconds; unclear ones appear in **Review**.

The Windows app draws its window with Microsoft Edge WebView2, which is part of Windows 11 and of up-to-date Windows 10. If it is missing, SortSense opens in your browser instead; [install WebView2](https://developer.microsoft.com/microsoft-edge/webview2/) to get the window.

---

## User Data Location

All user data lives in `%USERPROFILE%\.sortsense\`:

```
~\.sortsense\
  settings.json    — your choices on the Preferences page
  rules.json       — your saved organization rules
  history.json     — move history (for Undo)
  state.json       — files waiting for review
  sortsense.log    — diagnostic log; stays on this computer
  tessdata\        — optional: extra languages for reading scans (create it yourself)
  .welcome_shown   — marker file (delete to see the welcome page again)
```

**Uninstalling does NOT delete this folder.** Your rules and history survive uninstall/reinstall.

---

## Enable Optional AI (Ollama + Gemma)

> **SortSense works fully without this, and AI is off by default.** Gemma is only a second opinion for documents the offline engine is unsure about.

```powershell
# 1. Install Ollama: https://ollama.com/download/windows

# 2. Pull the Gemma model (several GB, only needed once)
ollama pull gemma4:e4b
```

3. In SortSense, open **Preferences** and turn on the AI switch.

Turn the switch off to stop using it.

## Read Scans in Other Languages

SortSense reads English scans out of the box. For another language, download its file from [tessdata_fast](https://github.com/tesseract-ocr/tessdata_fast) (for example `hin.traineddata` for Hindi), create the folder `%USERPROFILE%\.sortsense\tessdata`, and put it there together with `eng.traineddata` from the same page.

---

## Multi-PC Testing Checklist

For each test machine, verify:

- [ ] Installer runs without admin rights
- [ ] App launches from Start Menu shortcut
- [ ] App launches from Desktop shortcut
- [ ] Deterministic mode: drop a recognizable PDF/TXT (e.g. an electricity bill) into the watched folder → it is renamed and filed within a few seconds
- [ ] An unclear document stays in place and appears in Review
- [ ] Create a new folder such as `Documents\Electricity Bills` → the next bill goes there without a restart
- [ ] Proposal has a content-based filename (not the opaque original name)
- [ ] **File it** moves the file and shows it in History
- [ ] Undo restores the file to its original path with its original name
- [ ] **Leave it there** leaves the file untouched
- [ ] A Word file, a scanned PDF and a photo of a bill are each renamed and filed
- [ ] Add a watched folder in Preferences, restart → the choice is kept
- [ ] When a newer version is published, a message says it is ready, and closing SortSense installs it
- [ ] Leave a file in Review, restart → it is still there
- [ ] Uninstall → `~\.sortsense\` survives → Reinstall → rules/history intact
- [ ] Switch to light mode, restart → the choice is kept
- [ ] (If AI is turned on and the model is pulled) Preferences shows "Ready" under Local AI
- [ ] (Default, AI off) The sidebar shows "Watching" and the name of your folder

---

## Reporting Issues

Please include:
- Windows version (`winver`)
- SortSense version (Windows: Settings → Apps → Installed apps; Ubuntu: `sortsense --version`)
- Whether Ollama is installed and which model
- Steps to reproduce
- Screenshot of the problem, and `sortsense.log` if you can share it

Open an issue at: https://github.com/Minnolter12/SortSense/issues
