# Changelog

## 1.1.0 (unreleased)

### Added
- Works completely without AI. Gemma is optional and off by default.
- Renames junk files from their content, and leaves good names alone.
- Uses the folders you already have, including ones created while it is running.
- Reads Word, PowerPoint and Excel files, scanned PDFs, and photos of documents, all offline.
- Settings are saved, including the sorted folder and whether files move automatically.
- The review queue survives a restart, and files that arrive while SortSense is closed are handled at the next start.
- Local REST API for a new frontend (`python -m app.main --serve`).
- Installers for Windows (`SortSense-Setup.exe`) and Ubuntu (`SortSense.deb`), built automatically for each version tag.
- Search across the file lists (Ctrl+F), sorting in the review queue, and a filter in the activity log.
- The chosen theme (light, dark or as in Windows) is kept for the next launch.
- The history records how sure SortSense was about each move.
- Diagnostic log in `~/.sortsense/sortsense.log`.

### Changed
- New design for all screens, light by default, with a matching dark mode. All of it can be used with the keyboard, and it adapts to small windows and display scaling.
- History shows local time and groups moves by day.
- Recognized files are filed automatically. Turn this off in Settings to approve every file yourself.
- Rules that match on facts are followed without asking. Conflicting rules go to review.
- Only one copy of SortSense can run at a time.
- PDF reading now uses pypdfium2 and tesserocr in place of PyMuPDF, whose AGPL licence did not fit an MIT project.

### Fixed
- Light mode now applies to the whole window.
- The Review Queue says why a file could not be approved instead of doing nothing.
- Long paths in Preview Plan are no longer cut off.
- Saving Settings with several watched folders produced an invalid path.
- PDFs processed at the same time could crash the PDF library.
- A file that could not be moved, for example because it was open, disappeared from view. It now stays in the Review Queue.
- Rules added from the command line while the app was open could be lost.
- Simultaneous moves could collide; a damaged rules or history file could be erased.

## 1.0.0
- First release.
