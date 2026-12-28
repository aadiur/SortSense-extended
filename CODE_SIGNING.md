# Code signing policy

**Status: applied for, not active yet.** Until this line is gone, the Windows installer is not signed.

Free code signing provided by [SignPath.io](https://about.signpath.io), certificate by
[SignPath Foundation](https://signpath.org).

## Roles
| Role | Who |
| --- | --- |
| Authors (may change the source code) | [aadiur](https://github.com/aadiur) |
| Reviewers (check changes from anyone else) | [aadiur](https://github.com/aadiur) |
| Approvers (allow each release to be signed) | [aadiur](https://github.com/aadiur) |

## What is signed
Only `SortSense.exe` and `SortSense-Setup.exe`, built from this repository by its public
[GitHub workflow](.github/workflows/release.yml). Every signature is approved by hand. Libraries from other
projects are included as their authors published them and are not signed in our name; they are listed in
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

## Privacy
SortSense never transfers your files or anything about them. It asks GitHub for new versions by itself,
which can be turned off. See [PRIVACY.md](PRIVACY.md).
