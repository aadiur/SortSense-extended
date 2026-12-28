# Changelog

## 1.2.6
- The optional local AI works in the installed app. With [Ollama](https://ollama.com) and a model on your computer, turn on "Ask a local AI when unsure" in Preferences. Until now the downloads were built without it.
- The AI's answer is used only when it is at least as sure as SortSense itself, and it chooses from the same few broad folders.

## 1.2.5
- Files are judged by what their words mean, not only by lists of known words: a small table for 240,000 English words says how much each speaks for study, money, work, health, travel, home or books. It is part of the app and needs no internet and no AI model.
- Question papers, letters and lists in Hindi, Tamil, Telugu, Kannada and Malayalam are recognised.
- Slides are no longer taken for tickets or invoices because of one word such as "gate" or "vendor".
- Books, notices to residents, notes and plain lists find their folder instead of waiting.
- Better names: letters without a title, spreadsheets with a title above the table, kinds of tickets, and slides that already carry their own title as a name.

## 1.2.4
- Short slides are understood: `LDUR.pptx` or `AVL.pptx` goes to Education with the rest of the course. SortSense knows many more technical terms, and a word such as "address" no longer makes a file personal.
- An unclear file joins the filed documents that use the same words. An unclear presentation goes where your other presentations went. When many files arrive together, the unclear ones are decided last.
- Pictures inside Word and PowerPoint files are read when there is little text beside them, and old `.doc` and `.ppt` files are read too.
- A file that is open in another program is tried again until it can be moved, instead of only once.
- Removing a copy number such as "(1)" no longer changes the rest of the name.

## 1.2.3
- `SortSense.exe` and the installer show their name and version under Properties, and the installer links to this project.
- A privacy page (`PRIVACY.md`) says what the app connects to and is installed with it.

## 1.2.2
- Files of every kind are sorted. Photos, videos, music, archives, installers and code go to a folder for their kind and keep their name. An installer that was just downloaded stays until the next start, so it can still be opened.
- Many more documents are recognized: IDs, visas, loan and investment papers, quotations, scans and test reports, timetables, lab records, invitations, manuals, tickets, recipes and more. Everything else goes by its vocabulary, so readable files no longer wait in Review.
- Names such as `CAS_nov26.pdf` or `HT_23CSE114.pdf` are replaced by a name that says what the file is.
- Updates: SortSense looks every 30 minutes instead of every 6 hours, no longer depends on GitHub's hourly limit, continues a download that was cut off, and says so after it was updated.
- The Windows installer no longer asks to accept a licence.

## 1.2.1
- Files are filed instead of queued. SortSense uses your closest folder, or makes one of a few broad ones (Education, Finance, Work, Personal, Medical, Travel). Only files without any clue wait in Review.
- University exam papers are recognized and named after the course, the exam and the date.
- Files without readable text go by their name, or to the folder that holds similar files.
- Files already waiting are looked at again after an update, and when a rule is added.
- Copy numbers added by the browser, such as `(3)`, are removed.
- The switch under the menu is now a small pause button.
- Updates always arrive by themselves; the update box in Preferences is gone.
- Ubuntu 24.04: SortSense no longer crashes at the start with current graphics drivers.
- Ubuntu: the package now installs every library its window needs. Without them SortSense opened in the browser.

## 1.2.0

### Added
- Installed copies update themselves from GitHub releases.
- A switch for dark and light beside the logo; the new theme spreads from it.

### Changed
- Deleting a rule is one button that turns into its own progress bar. Press it again to keep the rule.
- More fluid motion: tabs stretch and settle, pages pour in, and the glass follows the pointer.
- Rules no longer have an on/off switch, and Preferences no longer shows the folder for files that fit nowhere else (`Documents/Sorted` unless you chose another).

## 1.1.0

### Added
- Works completely without AI. Gemma is optional and off by default.
- Renames junk files from their content, and leaves good names alone.
- Uses the folders you already have, including ones created while it is running.
- Reads Word, PowerPoint and Excel files, scanned PDFs, and photos of documents, all offline.
- Settings are saved, including the sorted folder and whether files move automatically.
- The review queue survives a restart, and files that arrive while SortSense is closed are handled at the next start.
- Local REST API for a new frontend (`python -m app.main --serve`).
- Installers for Windows (`SortSense-Setup.exe`) and Ubuntu (`SortSense.deb`), built automatically for each version tag.
- A preview of what would happen to your files, before anything moves.
- Rules can be dragged into order; the higher one wins when two fit the same file.
- Search in the history. Each move shows why the file went there and how sure SortSense was.
- The chosen theme (dark, light or as in the system) is kept for the next launch.
- Diagnostic log in `~/.sortsense/sortsense.log`.

### Changed
- A new interface with an opening animation: charcoal and sand by default, or cream and ink. It works with the keyboard and respects the system's reduced-motion setting. Starting SortSense twice brings the open window to the front.
- History shows local time and groups moves by day.
- Recognized files are filed automatically. Turn this off in Preferences to approve every file yourself.
- Rules that match on facts are followed without asking. Conflicting rules go to review.
- Only one copy of SortSense can run at a time.
- PDF reading now uses pypdfium2 and tesserocr in place of PyMuPDF, whose AGPL licence did not fit an MIT project.

### Fixed
- Review says why a file could not be moved instead of doing nothing.
- Saving Settings with several watched folders produced an invalid path.
- PDFs processed at the same time could crash the PDF library.
- A file that could not be moved, for example because it was open, disappeared from view. It now stays in Review.
- Rules added from the command line while the app was open could be lost.
- Simultaneous moves could collide; a damaged rules or history file could be erased.

## 1.0.0
- First release.
