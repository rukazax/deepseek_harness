#!/usr/bin/env bash
# Сборка APK без Gradle: aapt2 -> javac -> d8 -> zipalign -> apksigner.
# Требуется: JDK 17+, Android SDK (build-tools 35.0.0, platform android-35).
#
#   ./build.sh              собрать и подписать релиз
#   ./build.sh --debug      отладочная сборка (debug-ключ, без минификации)
set -euo pipefail

SDK="${ANDROID_HOME:-/opt/android-sdk}"
BT="$SDK/build-tools/35.0.0"
PLATFORM="$SDK/platforms/android-35/android.jar"
ROOT="$(cd "$(dirname "$0")" && pwd)"
BUILD="$ROOT/build"
DIST="$ROOT/dist"
VERSION_NAME="1.9.46"
VERSION_CODE="73"

KEYSTORE="${DSH_KEYSTORE:-/root/.x1o/dsh-android/dsh-release.jks}"
KEYPASS_FILE="${DSH_KEYPASS_FILE:-/root/.x1o/dsh-android/keystore.pass}"
KEY_ALIAS="${DSH_KEY_ALIAS:-dsh}"

for f in "$BT/aapt2" "$BT/d8" "$BT/zipalign" "$BT/apksigner" "$PLATFORM"; do
  [ -e "$f" ] || { echo "не найдено: $f" >&2; exit 1; }
done
command -v javac >/dev/null || { echo "нужен JDK (javac)" >&2; exit 1; }

rm -rf "$BUILD"
mkdir -p "$BUILD/gen" "$BUILD/classes" "$BUILD/dex" "$DIST"

echo "[1/6] ресурсы (aapt2 compile)"
"$BT/aapt2" compile --dir "$ROOT/res" -o "$BUILD/res.zip"

echo "[2/6] линковка манифеста и ресурсов"
"$BT/aapt2" link \
  "$BUILD/res.zip" \
  -o "$BUILD/unsigned.apk" \
  -I "$PLATFORM" \
  --manifest "$ROOT/AndroidManifest.xml" \
  -A "$ROOT/assets" \
  --java "$BUILD/gen" \
  --auto-add-overlay \
  --min-sdk-version 26 \
  --target-sdk-version 35 \
  --version-code "$VERSION_CODE" \
  --version-name "$VERSION_NAME"

echo "[3/6] javac"
find "$ROOT/java" "$BUILD/gen" -name '*.java' > "$BUILD/sources.txt"
javac -encoding UTF-8 -source 11 -target 11 -Xlint:-options \
  -classpath "$PLATFORM" -d "$BUILD/classes" @"$BUILD/sources.txt"

echo "[4/6] dex (d8)"
find "$BUILD/classes" -name '*.class' > "$BUILD/classes.txt"
"$BT/d8" --lib "$PLATFORM" --min-api 26 --release \
  --output "$BUILD/dex" @"$BUILD/classes.txt"
python3 - "$BUILD/unsigned.apk" "$BUILD/dex/classes.dex" <<'PYEOF'
import sys, zipfile
apk, dex = sys.argv[1], sys.argv[2]
with zipfile.ZipFile(apk, "a", zipfile.ZIP_DEFLATED) as z:
    z.write(dex, "classes.dex")
PYEOF

echo "[5/6] zipalign"
"$BT/zipalign" -f -p 4 "$BUILD/unsigned.apk" "$BUILD/aligned.apk"

echo "[6/6] подпись"
if [ "${1:-}" = "--debug" ]; then
  KS="${HOME}/.android/debug.keystore"
  if [ ! -f "$KS" ]; then
    mkdir -p "$(dirname "$KS")"
    keytool -genkeypair -v -keystore "$KS" -storepass android -keypass android \
      -alias androiddebugkey -keyalg RSA -keysize 2048 -validity 10000 \
      -dname "CN=Android Debug,O=Android,C=US" >/dev/null 2>&1
  fi
  OUT="$DIST/dsh-$VERSION_NAME-debug.apk"
  "$BT/apksigner" sign --ks "$KS" --ks-pass pass:android --key-pass pass:android \
    --out "$OUT" "$BUILD/aligned.apk"
else
  if [ ! -f "$KEYSTORE" ]; then
    echo "нет ключа $KEYSTORE — создайте:" >&2
    echo "  keytool -genkeypair -keystore $KEYSTORE -alias $KEY_ALIAS \\" >&2
    echo "    -keyalg RSA -keysize 4096 -validity 10000 -dname 'CN=DSH Android, O=x1o.ru, C=RU'" >&2
    exit 1
  fi
  PASS="$(cat "$KEYPASS_FILE")"
  OUT="$DIST/dsh-$VERSION_NAME.apk"
  "$BT/apksigner" sign --ks "$KEYSTORE" --ks-key-alias "$KEY_ALIAS" \
    --ks-pass "pass:$PASS" --key-pass "pass:$PASS" \
    --min-sdk-version 26 --out "$OUT" "$BUILD/aligned.apk"
fi

"$BT/apksigner" verify --print-certs "$OUT" | head -6
ls -lh "$OUT"
echo "готово: $OUT"
