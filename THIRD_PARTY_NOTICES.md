# Third-Party Software

SortSense is MIT licensed. The packaged app also contains the components below, under their own
licences. All of them allow free and commercial use.

| Component | Licence |
| --- | --- |
| Python | PSF License |
| pypdfium2, with PDFium | BSD-3-Clause / Apache 2.0 |
| tesserocr, with Tesseract and Leptonica | MIT, with Apache 2.0 and BSD-2-Clause |
| `tessdata_fast` English data | Apache 2.0 (`assets/tessdata/LICENSE`) |
| WordNet 3.0, from which `assets/glossary.txt` is derived | WordNet License (`assets/WORDNET_LICENSE.txt`) |
| Explosion Vectors, from which `assets/words.bin` is computed | CC0 |
| pypdf | BSD-3-Clause |
| Pillow | MIT-CMU |
| certifi | MPL 2.0 |
| Pydantic | MIT |
| watchdog | Apache 2.0 |
| FastAPI and Starlette | MIT and BSD-3-Clause |
| Uvicorn, h11 and python-multipart | BSD-3-Clause, MIT and Apache 2.0 |
| pywebview, with bottle and proxy_tools | BSD-3-Clause, MIT and BSD |
| Microsoft WebView2 SDK and pythonnet (Windows) | BSD-3-Clause and MIT |
| Qt, Qt WebEngine and Qt for Python (Ubuntu) | LGPL-3.0; Qt WebEngine contains Chromium, mostly BSD-3-Clause |
| QtPy (Ubuntu) | MIT |
| Outfit and Hepta Slab fonts | SIL Open Font License 1.1 (`app/web/fonts/LICENSE.txt`) |

Qt is included unmodified as separate shared libraries, which you may replace with your own build.
Its source code is at <https://download.qt.io/official_releases/qt/> and
<https://code.qt.io/cgit/pyside/pyside-setup.git/>. On Ubuntu the licence text is in
`/usr/share/common-licenses/LGPL-3`.
