#!/usr/bin/env bash
# Package dist/SortSense (made by PyInstaller on Linux) as dist/SortSense.deb.
#   python -m PyInstaller sortsense.spec --noconfirm && installer/linux/build_deb.sh
set -euo pipefail
cd "$(dirname "$0")/../.."
DIST="${1:-dist}"
[ -x "$DIST/SortSense/SortSense" ] || { echo "Build the app first: python -m PyInstaller sortsense.spec --noconfirm" >&2; exit 1; }

version=$(sed -n 's/^__version__ = "\(.*\)"$/\1/p' app/__init__.py)
root=$(mktemp -d)
trap 'rm -rf "$root"' EXIT
chmod 755 "$root"
install -d "$root/opt" "$root/usr/bin" "$root/DEBIAN"
cp -r "$DIST/SortSense" "$root/opt/sortsense"
ln -s /opt/sortsense/SortSense "$root/usr/bin/sortsense"
install -Dm644 installer/linux/sortsense.desktop "$root/usr/share/applications/sortsense.desktop"
install -Dm644 assets/icon.png "$root/usr/share/icons/hicolor/512x512/apps/sortsense.png"
install -Dm644 LICENSE "$root/usr/share/doc/sortsense/copyright"
install -Dm644 THIRD_PARTY_NOTICES.md "$root/usr/share/doc/sortsense/THIRD_PARTY_NOTICES.md"
chmod -R u=rwX,go=rX "$root/opt" "$root/usr"

# The newest C library symbol used by any bundled file decides which systems can run the app
glibc=$(find "$root/opt/sortsense" -type f \( -name '*.so*' -o -name SortSense \) -exec objdump -T {} + 2>/dev/null \
        | grep -o 'GLIBC_2\.[0-9]*' | sort -uV | tail -1 | cut -d_ -f2)
cat > "$root/DEBIAN/control" <<EOF
Package: sortsense
Version: $version
Architecture: amd64
Maintainer: SortSense Team <https://github.com/Minnolter12/SortSense/issues>
Installed-Size: $(du -sk --exclude=DEBIAN "$root" | cut -f1)
Depends: libc6 (>= ${glibc:?could not determine the C library version}), libx11-6, libfontconfig1, libnss3, libegl1, libgl1, libdbus-1-3, libxkbcommon-x11-0, libxcb1, libxcb-cursor0, libxcb-dri3-0, libwayland-client0, libwayland-cursor0, libwayland-egl1, libwayland-server0, libdrm2, libgssapi-krb5-2, libstdc++6, libgcc-s1, libxcb-icccm4, libxcb-image0, libxcb-keysyms1, libxcb-randr0, libxcb-render-util0, libxcb-shape0, libxcb-xinerama0, libxcomposite1, libxdamage1, libxrandr2, libxtst6, libxkbfile1, libasound2 | libasound2t64, xdg-utils, ca-certificates, pkexec | policykit-1
Section: utils
Priority: optional
Homepage: https://github.com/Minnolter12/SortSense
Description: Offline file organizer
 Reads new downloads, gives them meaningful names and files them into the
 right folder. Everything happens on this computer.
EOF
dpkg-deb --root-owner-group -Zxz --build "$root" "$DIST/SortSense.deb"
