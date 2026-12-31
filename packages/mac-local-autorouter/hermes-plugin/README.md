# Hermes model-provider plugin: local-autorouter (optional)

Native path (no core changes): copy this folder to
`$HERMES_HOME/plugins/model-providers/local-autorouter/` (on the Mac:
`/Users/rukazax/.hermes/plugins/model-providers/local-autorouter/`), set
`LOCAL_AUTOROUTER_API_KEY=local` in the Hermes env, restart Hermes.

The simpler, proven path is the config provider (used by `deploy-autorouter-mac.sh`):

```yaml
providers:
  local-autorouter:
    api: http://127.0.0.1:8801/v1
    name: Local AutoRouter
    api_key: null
```

Both survive Hermes updates (no core edits, rule §61).
