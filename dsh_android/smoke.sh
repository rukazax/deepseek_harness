#!/usr/bin/env bash
# Единая проверка релиза DSH Android: подпись, badging, version.json, HTTP 200, sha256, страница.
#   ./smoke.sh            — проверить текущую опубликованную версию (из https://x1o.ru/android/version.json)
#   ./smoke.sh 1.9.47     — проверить конкретную версию (должна быть в dist/)
set -euo pipefail
ROOT="$(cd "$(dirname "$0")" && pwd)"
SDK="${ANDROID_HOME:-/opt/android-sdk}"
BT="$SDK/build-tools/35.0.0"
TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT

curl -fsS --max-time 20 https://x1o.ru/android/version.json -o "$TMP/version.json"
VER="${1:-}"
if [ -z "$VER" ]; then
  VER="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["versionName"])' "$TMP/version.json")"
fi
APK_LOCAL="$ROOT/dist/dsh-$VER.apk"
[ -f "$APK_LOCAL" ] || { echo "FAIL: нет локального APK $APK_LOCAL"; exit 1; }

echo "== 1. apksigner verify"
"$BT/apksigner" verify --verbose --print-certs "$APK_LOCAL" > "$TMP/sign.txt"
if ! grep -q "Verified using v2 scheme.*true" "$TMP/sign.txt" || ! grep -q "Verified using v3 scheme.*true" "$TMP/sign.txt"; then
  echo "FAIL: нет подписи v2/v3"; cat "$TMP/sign.txt"; exit 1
fi
CERT="$(grep -m1 'SHA-256 digest' "$TMP/sign.txt" | sed 's/.*: //')"
echo "   OK: v2/v3, cert $CERT"

echo "== 2. badging"
"$BT/aapt2" dump badging "$APK_LOCAL" > "$TMP/badging.txt"
PACKAGE_LINE="$(head -1 "$TMP/badging.txt")"
CODE="$(echo "$PACKAGE_LINE" | sed -n "s/.*versionCode='\([0-9]*\)'.*/\1/p")"
NAME="$(echo "$PACKAGE_LINE" | sed -n "s/.*versionName='\([^']*\)'.*/\1/p")"
echo "   versionName=$NAME versionCode=$CODE"
[ "$NAME" = "$VER" ] || { echo "FAIL: badging versionName=$NAME != $VER"; exit 1; }

echo "== 3. version.json vs APK и исходники"
python3 - "$TMP/version.json" "$APK_LOCAL" "$VER" "$CODE" "$ROOT" <<'PY'
import json, sys, hashlib, os, re
v=json.load(open(sys.argv[1])); apk=sys.argv[2]; ver=sys.argv[3]; code=sys.argv[4]; root=sys.argv[5]
errs=[]
if v.get('versionName')!=ver: errs.append(f"version.json versionName={v.get('versionName')} != {ver}")
if str(v.get('versionCode'))!=str(code): errs.append(f"version.json versionCode={v.get('versionCode')} != apk {code}")
if v.get('apk')!=f"https://x1o.ru/android/dsh-{ver}.apk": errs.append(f"version.json apk url={v.get('apk')}")
size=os.path.getsize(apk); sha=hashlib.sha256(open(apk,'rb').read()).hexdigest()
if int(v.get('size',-1))!=size: errs.append(f"version.json size={v.get('size')} != {size}")
if v.get('sha256')!=sha: errs.append("version.json sha256 != sha256(apk)")
# исходники должны соответствовать версии
bs=open(os.path.join(root,'build.sh'),encoding='utf-8').read()
m=re.search(r'VERSION_NAME="([^"]+)"',bs); n=re.search(r'VERSION_CODE="([^"]+)"',bs)
if not m or m.group(1)!=ver: errs.append(f"build.sh VERSION_NAME={m.group(1) if m else None} != {ver}")
if not n or n.group(1)!=str(code): errs.append(f"build.sh VERSION_CODE={n.group(1) if n else None} != {code}")
ai=open(os.path.join(root,'java/ru/x1o/dsh/AppInfo.java'),encoding='utf-8').read()
m2=re.search(r'VERSION\s*=\s*"([^"]+)"',ai)
if not m2 or m2.group(1)!=ver: errs.append(f"AppInfo.VERSION={m2.group(1) if m2 else None} != {ver}")
print("   OK: url, size %d, sha256 %s…, build.sh/AppInfo совпадают" % (size, sha[:12]) if not errs else "FAIL: "+"; ".join(errs))
sys.exit(1 if errs else 0)
PY

echo "== 4. HTTP APK"
URL="https://x1o.ru/android/dsh-$VER.apk"
HTTP="$(curl -sS -o "$TMP/down.apk" -w '%{http_code}' --max-time 90 "$URL")"
[ "$HTTP" = "200" ] || { echo "FAIL: HTTP $HTTP $URL"; exit 1; }
cmp -s "$TMP/down.apk" "$APK_LOCAL" || { echo "FAIL: скачанный APK отличается от локального"; exit 1; }
echo "   OK: HTTP 200, байт-в-байт"

echo "== 5. страница dsh-app.html"
curl -fsS --max-time 20 https://x1o.ru/dsh-app.html -o "$TMP/page.html"
grep -q "dsh-$VER.apk" "$TMP/page.html" || { echo "FAIL: на странице нет ссылки dsh-$VER.apk"; exit 1; }
grep -q "$VER" "$TMP/page.html" || { echo "FAIL: на странице нет версии $VER"; exit 1; }
echo "   OK: ссылка и версия на странице"

echo "SMOKE OK: DSH Android $VER (versionCode $CODE)"
