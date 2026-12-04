# Security (EN)

See [RU version](../ru/security.md). Summary:

- Credentials live in `_secrets/credentials.json` (outside the repo); never commit tokens, passwords,
  cookies, session files or personal data.
- Read-only MCP tools are safe; write operations (POST/PUT/PATCH/DELETE, sending) require `confirm=true`.
- Recommendations: do not sync `_secrets`; revoke credentials on compromise; verify `MANIFEST.sha256`;
  review diffs for secrets before publishing.
