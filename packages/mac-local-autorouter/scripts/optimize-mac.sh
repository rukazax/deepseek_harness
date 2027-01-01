#!/bin/bash
# MacBook Air M5 privacy / resource optimization (idempotent; run on the Mac).
# Needs sudo (password from stdin or SSHPASS).
#   ssh ai-nas@192.168.131.140 'bash -s' < scripts/optimize-mac.sh
set -u

if [ -z "${SSHPASS:-}" ]; then read -r SSHPASS; fi

# 1. Apple advertising / analytics / Siri data sharing (per GUI user rukazax)
printf '%s\n' "$SSHPASS" | sudo -S -p '' bash -c '
  U=rukazax
  sudo -u $U -H defaults write com.apple.AdLib allowApplePersonalizedAdvertising -bool false
  sudo -u $U -H defaults write com.apple.AdLib allowIdentifierForAdvertising -bool false
  sudo -u $U -H defaults write com.apple.AdLib forceLimitAdTracking -bool true
  sudo -u $U -H defaults write com.apple.SubmitDiagInfo AutoSubmit -bool false
  sudo -u $U -H defaults write com.apple.SubmitDiagInfo ThirdPartyDataSubmit -bool false
  sudo -u $U -H defaults write com.apple.assistant.support "Siri Data Sharing Opt-In Status" -int 2
  sudo -u $U -H defaults write com.apple.lookup.shared LookupSuggestionsDisabled -bool true

  # 2. Touch ID for sudo (login Touch ID is a system setting: bioutil -r -> unlock=1)
  if [ ! -f /etc/pam.d/sudo_local ]; then
    printf "# sudo_local: local config file which survives system update and is included for sudo\n# Touch ID for sudo (fingerprint on par with password)\nauth       sufficient     pam_tid.so\n" > /etc/pam.d/sudo_local
    chown root:wheel /etc/pam.d/sudo_local; chmod 644 /etc/pam.d/sudo_local
  fi
'

# 3. Keep Spotlight from indexing the huge model/engine tree (CPU/IO)
touch "$HOME/LLM/.metadata_never_index" 2>/dev/null || true

echo "== verify =="
defaults read com.apple.AdLib 2>/dev/null | grep -E 'allowApplePersonalizedAdvertising|allowIdentifierForAdvertising|forceLimitAdTracking'
defaults read com.apple.SubmitDiagInfo 2>/dev/null | grep -E 'AutoSubmit|ThirdPartyDataSubmit'
grep -c pam_tid /etc/pam.d/sudo_local 2>/dev/null
bioutil -r 2>/dev/null | grep -i unlock | head -2
ls -la "$HOME/LLM/.metadata_never_index" 2>/dev/null
echo "DONE"
