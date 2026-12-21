# AutoRouter-Polz

A virtual DeepSeek Harness provider `autorouter-polza` (visible group
**AutoRouter-Polz**).

- Chooses the **cheapest suitable model** from the tier pools (`simpleModels`,
  `complexModels`, `largeModels`) and the **cheapest official provider** of that
  model by effective price (prompt, completion, cache read, price windows).
- Considers prompt length/markers, tools, images, selected reasoning effort and
  the remaining context window.
- Keeps the selection sticky inside a session (persisted in
  `$DSH_HOME/autorouter-polza/state.json`) so prompt cache is not lost; retries
  provider/model failures before the first content chunk and remembers provider
  cooldowns (`provider-cooldown.json`).
- In the composer model seat shows the `AutoRouter-Polz` badge, the current
  model name and the model's icon (like the Polza catalog).
- API key comes from `POLZA_API_KEY` via DSH credentials; non-official providers
  are excluded by default. Decisions are logged to
  `/var/log/dsh-autorouter-polza.log`.

Settings (the `autorouter-polza` row in `cordis.patch.yml`) are the same as in
the Russian detail document.

Limitations: quality is defined by the pools; no automatic cross-model fallback
outside the retry loop; the icon uses the Polza icon proxy and falls back to a
built-in mark; cache-write/image/web-search tariffs are not priced (only
prompt/cacheRead/completion in RUB).
