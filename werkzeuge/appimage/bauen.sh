#!/bin/sh
# Baut KupKon-x86_64.AppImage. Läuft in einem Debian-12-Container (wie die Docker-Version der App), braucht also nur Docker oder Podman:
#   docker run --rm -v "$PWD":/quelle -w /quelle python:3.13-slim-bookworm sh werkzeuge/appimage/bauen.sh
# Ergebnis: ./dist/KupKon-x86_64.AppImage
# Mitgenommen wird alles außer der glibc (die hat jedes Linux): Python, die Pakete, CalculiX und deren Bibliotheken.
# Debian 12 hat glibc 2.36, die AppImage läuft also auf allen Systemen ab etwa 2023 (Bazzite, Fedora, Ubuntu 24.04, CachyOS ...).
set -eu
APPDIR=/tmp/KupKon.AppDir
rm -rf "$APPDIR" && mkdir -p "$APPDIR/usr/lib" "$APPDIR/usr/bin" "$APPDIR/usr/share/fonts/dejavu" dist

apt-get update -qq
apt-get install -y -qq --no-install-recommends calculix-ccx libglu1-mesa libgl1 libxrender1 libxcursor1 libxft2 libxinerama1 libxi6 \
  libxext6 libxfixes3 libxrandr2 libsm6 libice6 libxkbcommon0 libxkbcommon-x11-0 libfontconfig1 libfreetype6 libegl1 libopengl0 libdbus-1-3 \
  libgomp1 fonts-dejavu-core file wget ca-certificates >/dev/null

# Python (das offizielle Abbild liegt unter /usr/local) mit allen Paketen, ohne die Testwerkzeuge
mkdir -p "$APPDIR/usr/local"
cp -a /usr/local/bin /usr/local/lib /usr/local/include "$APPDIR/usr/local/"
grep -v -E '^(pytest|httpx)' requirements.txt > /tmp/pakete.txt
"$APPDIR/usr/local/bin/python3" -m pip install --no-cache-dir --no-warn-script-location -q -r /tmp/pakete.txt
find "$APPDIR/usr/local" -name '__pycache__' -prune -exec rm -rf {} +
rm -rf "$APPDIR/usr/local/lib/python3.13/test" "$APPDIR/usr/local/lib/python3.13/idlelib" "$APPDIR/usr/local/lib/python3.13/tkinter" "$APPDIR/usr/local/include" \
  "$APPDIR"/usr/local/lib/python3.13/lib-dynload/_tkinter*.so

# CalculiX und Schriften
cp /usr/bin/ccx "$APPDIR/usr/bin/"
dpkg-query -W -f '${Version}' calculix-ccx > "$APPDIR/usr/share/ccx-version"
cp /usr/share/fonts/truetype/dejavu/DejaVuSans.ttf /usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf "$APPDIR/usr/share/fonts/dejavu/"

# Gemeinsame Bibliotheken von ccx, Python und allen Paket-Modulen einsammeln; die glibc bleibt die des Zielsystems
GLIBC='^(linux-vdso|ld-linux|libc|libm|libdl|libpthread|librt|libresolv|libutil|libnsl|libanl|libmvec)\.so'
for d in "$APPDIR/usr/bin/ccx" "$APPDIR/usr/local/bin/python3" $(find "$APPDIR/usr/local" -name '*.so*' -type f); do
  ldd "$d" 2>/dev/null | awk '/=> \//{print $3}'
done | sort -u | while read -r bib; do
  name="$(basename "$bib")"
  echo "$name" | grep -q -E "$GLIBC" && continue
  [ -e "$APPDIR/usr/local/lib/$name" ] && continue
  cp -L "$bib" "$APPDIR/usr/lib/"
done
# gmsh lädt OpenGL-Bibliotheken nur für Fenster, die KupKon nie öffnet; trotzdem mitnehmen, damit das Laden nie scheitert
for bib in libGLU.so.1 libGL.so.1 libGLX.so.0 libGLdispatch.so.0 libX11.so.6 libxcb.so.1 libXau.so.6 libXdmcp.so.6; do
  f="$(find /usr/lib/x86_64-linux-gnu -name "$bib" | head -1)"; [ -n "$f" ] && cp -nL "$f" "$APPDIR/usr/lib/" || true
done

# Prüfen: Jede Bibliothek muss sich auflösen lassen, sonst startet die AppImage woanders nicht
FEHLT=$(for d in "$APPDIR/usr/bin/ccx" "$APPDIR/usr/local/bin/python3" $(find "$APPDIR/usr" -name '*.so*' -type f); do
  LD_LIBRARY_PATH="$APPDIR/usr/lib:$APPDIR/usr/local/lib" ldd "$d" 2>/dev/null | grep 'not found' | sed "s|^|$(basename "$d"): |"
done | sort -u)
if [ -n "$FEHLT" ]; then echo "Fehlende Bibliotheken:"; echo "$FEHLT"; exit 1; fi

# Die App selbst, ohne Tests und lokale Daten
mkdir -p "$APPDIR/app"
cp -a app/. "$APPDIR/app/"
rm -f "$APPDIR/app/tcm_werkstoffe.json"
find "$APPDIR/app" -name '__pycache__' -prune -exec rm -rf {} +

cp werkzeuge/appimage/AppRun "$APPDIR/AppRun" && chmod +x "$APPDIR/AppRun"
cp werkzeuge/appimage/kupkon.desktop "$APPDIR/kupkon.desktop"
cp app/static/symbol.svg "$APPDIR/kupkon.svg"
cp LICENSE "$APPDIR/LICENSE" 2>/dev/null || true

# Packen
wget -q -O /tmp/appimagetool https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-x86_64.AppImage
chmod +x /tmp/appimagetool
ARCH=x86_64 /tmp/appimagetool --appimage-extract-and-run --no-appstream "$APPDIR" dist/KupKon-x86_64.AppImage
chown "$(stat -c %u:%g .)" dist dist/KupKon-x86_64.AppImage
ls -lh dist/KupKon-x86_64.AppImage
