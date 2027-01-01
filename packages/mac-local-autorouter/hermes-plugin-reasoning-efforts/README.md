# x1o-reasoning-efforts (Hermes plugin)

Пикер Hermes показывает уровень reasoning из `capabilities.reasoning_efforts`
(`/api/model/options`). Для sideloaded GGUF встроенный каталог Hermes записи не
имеет → показывается полная лестница (`none…ultra`), включая уровни, которые
chat-template отклоняет (`reasoning_effort "max" is not supported`).

Плагин подменяет в памяти `agent.reasoning_effort.explicit_route_efforts` и для
провайдера `llamacpp` отдаёт уровни из `~/.hermes/local-reasoning-efforts.json`
(файл пишет `scripts/sync-reasoning-efforts.py` по chat-template каждого GGUF).
Ядро Hermes не правится (§61), файл читается заново при изменении mtime.

## Установка (Mac)

```bash
cp -R hermes-plugin-reasoning-efforts ~/.hermes/plugins/x1o-reasoning-efforts
hermes plugins enable x1o-reasoning-efforts
cp scripts/sync-reasoning-efforts.py ~/.hermes/scripts/sync-reasoning-efforts.py
cp scripts/ru.x1o.hermes-reasoning-efforts.plist ~/Library/LaunchAgents/
launchctl bootstrap gui/501 ~/Library/LaunchAgents/ru.x1o.hermes-reasoning-efforts.plist
```

Шлюз подхватывает плагин без рестарта (`Gateway reloaded plugins`); для новых
моделей достаточно положить GGUF в `~/.hermes/models/` — LaunchAgent раз в 5
минут обновит JSON и `model_overrides`. Модели без `reasoning_effort` в шаблоне
получают `supports_reasoning: false` (контрол скрыт).
