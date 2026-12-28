# Privacy

SortSense reads, names and moves your files on your own computer. **It never sends your files, their
names, their contents, your rules or your history anywhere.** There is no account, no advertising and
no usage tracking.

## The one connection it makes by itself
An installed copy asks GitHub whether a newer version has been released: when it opens and every 30
minutes after that. If there is one, it is downloaded from GitHub. These requests contain the program's
name ("SortSense") and nothing about you or your files. As with every visit to a website, GitHub sees
your internet address; see [GitHub's privacy statement](https://docs.github.com/site-policy/privacy-policies/github-general-privacy-statement).

To turn this off, set the environment variable `SORTSENSE_AUTO_UPDATE=false`.

## Only if you switch it on
SortSense contains no AI model. If you turn on **Ask a local AI when unsure** in Preferences, the name and text of
an unclear document are given to Ollama at the address shown there, which is your own computer unless you
change it.

## What is kept on your computer
Settings, rules, history, a log and `memory.json` (the most frequent words of up to 400 files it has filed, so that
similar files can join them) are in the folder `.sortsense` in your user folder. Uninstalling
leaves them there; delete the folder to remove them.
