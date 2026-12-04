# dsh-x1o-autorouter

A virtual `autorouter` provider for DeepSeek Harness: it picks the cheapest adequate model per
request (prompt length, complexity, parallelism) and silently fails over to the paid API route when
the free web route is unavailable. The DSH core is never patched — the plugin lives in the profile.

Русская документация: [README.ru.md](./README.ru.md).

## Why

The DeepSeek web route (`chat.deepseek.com`) is free but limited: one request at a time, ~60 s per
answer, 16k output, and a login state that expires. The official API is paid yet stable, parallel and
unlimited by those caps. Choosing a model by hand for every message is busywork, so the plugin
decides instead.

## How it works

```mermaid
flowchart TD
    A[Agent request] --> B{Auxiliary request?<br/>purpose set}
    B -- yes --> C[cheap: deepseek-web/deepseek-chat]
    B -- no --> D{Analyse the last<br/>user message}
    D --> E{Parallel task<br/>or length > 40 000}
    E -- yes --> F[api: deepseek-official/deepseek-flash]
    E -- no --> G{Length ≥ 6 000,<br/>complexity marker,<br/>≥ 3 code fences}
    G -- yes --> H[deep: deepseek-web/deepseek-reasoner]
    G -- no --> C
    C --> I{Answer received?}
    H --> I
    I -- AUTH/QUOTA/TIMEOUT error --> F
    F --> J[Agent answer]
    I -- yes --> J
```

The plugin registers an adapter with `ctx.llm.registerAdapter()` and delegates each call through the
public `ctx.llm.stream()`. Settings live in the DSH profile (`$DSH_HOME/profiles/<profile>/cordis.patch.yml`),
so a DSH upgrade cannot overwrite them.

## Install

```bash
dsh plugin --profile web add dsh-x1o-autorouter
# or from this repository
dsh plugin --profile web add github:rukazax/deepseek_harness#packages/dsh-x1o-autorouter
```

Then select **AutoRouter · auto** (`autorouter/auto`) in the composer, or make it the default:

```yaml
- id: agent-default-model
  config:
    provider: autorouter
    model: auto
```

## Configuration

```yaml
- id: x1o-autorouter
  config:
    log: /var/log/x1o-autorouter.log
    cheapMaxChars: 6000        # below this length — the cheapest route
    reasonerMaxChars: 40000    # above this — go straight to the API
    routes:
      cheap: { provider: deepseek-web, model: deepseek-chat }
      deep: { provider: deepseek-web, model: deepseek-reasoner }
      api: { provider: deepseek-official, model: deepseek-flash }
```

`complexMarkers`, `parallelMarkers` and `failoverCodes` accept explicit lists.

## Log

```
2026-12-04T12:19:18.648Z route=cheap deepseek-web/deepseek-chat chars=242 reason="short simple request"
2026-12-04T12:19:44.476Z route=deep deepseek-web/deepseek-reasoner chars=7218 reason="length 7218 ≥ 6000"
2026-12-04T12:20:00.982Z route=api deepseek-official/deepseek-flash chars=46189 reason="length 46189 > 40000"
2026-12-04T12:22:05.710Z FAILOVER deepseek-web/deepseek-chat -> deepseek-official/deepseek-flash code=AUTH
```

Format: `route=<route> <provider/model> chars=<length> reason="<why>"`; failures are logged as
`FAILOVER <from> -> <to> code=<code>`.

## Verification (2026-12-04, DSH 0.2.2-rc.5)

| Request | Length | Logged route | Actual evidence |
|---|---|---|---|
| "2 + 2, one word" | 242 chars | `cheap` → `deepseek-web/deepseek-chat` | web ledger `ok:true, ms=6839` |
| technical text, "summarise in one sentence" | 7 218 chars | `deep` → `deepseek-web/deepseek-reasoner` | web ledger `ok:true` |
| 46k-char text, "count the word" | 46 189 chars | `api` → `deepseek-official/deepseek-flash` | 73 s answer, 400k tokens, 90% prompt-cache hit |
| "capital of France" after the web token died | 36 chars | `cheap` → **FAILOVER** `api` | web ledger `ok:false code=AUTH`, answer delivered in 1 s |

## Limitations

- The virtual provider makes the session history say `autorouter/auto`; the actual route is only in
  the plugin log.
- Streaming starts once the first content chunk arrives, so a failure can be replayed before any
  text is emitted — at the cost of slightly later first bytes.
- Failover covers failures before the first content chunk; a mid-answer break is not replayed.
- Token accounting is reported for the outer model, so inner per-route counters are approximate.

## Compatibility

`engines.dsh: >=0.2.2-rc.1 <0.3.0-0`, Node.js ≥ 22.19.
