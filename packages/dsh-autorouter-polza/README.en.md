# AutoRouter-Polz for DeepSeek Harness

English companion to [README.md](README.md). The plugin — provider
`autorouter-polza` with model `auto` — picks the cheapest suitable model from
the Polza.ai catalog and the cheapest official upstream provider for the current
task, while keeping the route sticky per session to preserve prompt caching.

![AutoRouter-Polz in the composer](assets/composer-label.png)

## How it chooses

1. Classify the human prompt: `simple` / `complex` / `large` by length, markers,
   code fences and parallel-work signals (injected system reminders are ignored).
2. Filter suitable models/providers: tools, image input, requested reasoning
   effort, and remaining context with room for the answer.
3. Price at the current UTC time:
   `(prompt − cached)·prompt + cached·cacheRead + completion·completion`
   including provider `pricing.overrides` peak windows.
4. Pick the cheapest model in the tier pool, then its cheapest official provider.
   Non-official providers are excluded by default.
5. Keep the chosen model+provider inside a session (persisted on disk) to avoid
   losing prompt cache; re-route on tier escalation or lack of context.
6. On a provider error before any content chunk, exclude that provider and retry
   with the next candidate (up to 8 attempts). Tool-count limits are remembered
   for the provider family for 24 h.

## Installation and verification

Install the local package through the DSH Plugin Manager (`install_bundle` with
`/root/deepseek_harness/packages/dsh-autorouter-polza`). Pure routing logic has
portable tests: `node test-router.mjs` and `node test-replay.mjs`.

The profile row `autorouter-polza` is configured in `cordis.patch.yml`:
`baseURL`, `apiKeyEnv`, `catalogTtlHours`, `log`, `cheapMaxChars`,
`reasonerMaxChars`, `allowUnofficialProviders`, `defaultOutputTokens`,
`charsPerToken`, `simpleModels`, `complexModels`, `largeModels`.

## Limitations

- Model quality is defined by the configured pools, not an independent benchmark.
- Non-official providers are not used by default.
- A failed chosen model does not automatically switch to a different model outside
  the retry loop; Polza's `allow_fallbacks` handles provider fallback within one
  model.
- The icon is fetched from the Polza plugin's catalog proxy; without that plugin
  a built-in fallback mark is shown.
- The cost estimate uses prompt/cacheRead/completion in RUB; cache-write, image input,
  web-search and internal-reasoning tariffs are not added. Providers with a currency other
  than RUB are excluded from comparison.
- For sessions with very large tool lists some cheap hosts reject the request;
  they are cooled down and the router falls through to other candidates.
