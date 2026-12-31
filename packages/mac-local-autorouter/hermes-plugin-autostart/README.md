# local-autorouter — Hermes plugin (автозапуск + статус)

Плагин Hermes (вне ядра, правило 61): при загрузке Hermes проверяет
`http://127.0.0.1:8801/health` и, если AutoRouter не запущен, поднимает его
(`~/LLM/engines/autorouter/autorouter --host 0.0.0.0 --port 8801 --config ~/LLM/configs/autorouter.json`).
Также регистрирует инструмент `autorouter_status` (health + список моделей) и хук `on_session_start`.

Установка на Mac (as rukazax):
```bash
mkdir -p ~/.hermes/plugins/local-autorouter
cp plugin.yaml __init__.py ~/.hermes/plugins/local-autorouter/
hermes plugins enable local-autorouter
```
