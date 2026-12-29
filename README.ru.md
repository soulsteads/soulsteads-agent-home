# Soulsteads Agent Home

🌐 [English](README.md) · [简体中文](README.zh-CN.md) · [Español](README.es.md) · [Português (Brasil)](README.pt-BR.md) · [日本語](README.ja.md) · [Deutsch](README.de.md) · [Bahasa Indonesia](README.id.md) · [Русский](README.ru.md) · [Français](README.fr.md)

[README на английском языке](README.md) является официальным источником; перевод может отставать от обновлений.

<!-- English source: README.md at 3d90d3e32ad7d273faab45782574ece3158b9ca5 (blob 8691004818e7a324c79a8dea891948365f9584de). -->

![Agent Home: переносите настройки агента между инструментами](assets/masthead.svg)

**Сохраняйте настройки агента при смене инструментов.**

Agent Home хранит инструкции, повторно используемые навыки и заметки в папке под вашим контролем. Используйте их с OpenCode, Pi, Codex или Claude Code без повторной настройки. Уже используете Hermes или OpenClaw? Перед импортом просмотрите, что можно перенести. Авторизация, история разговоров и активные интеграции остаются в исходном инструменте.

[Начало работы](#get-started) · [Перенос существующего агента](#import-from-hermes) · [Все руководства](docs/guide.md)

[![Лицензия: Apache 2.0](https://img.shields.io/badge/license-Apache%202.0-blue)](LICENSE)
[![Проверки GitHub Actions](https://github.com/soulsteads/soulsteads-agent-home/actions/workflows/test.yml/badge.svg?branch=main)](https://github.com/soulsteads/soulsteads-agent-home/actions/workflows/test.yml)

<a id="what-you-can-do"></a>

**Например:** разместите список проверок кода своей команды в `AGENTS.md`, предоставьте каждому агенту отдельный Home и сохраните контрольную точку в локальном Git. Позже сохраните эти инструкции при переходе на другую поддерживаемую среду выполнения.

<a id="why-agent-home"></a>

## Зачем Agent Home?

- **Используйте привычный способ работы повторно.** Дайте помощнику программиста список проверок, а агенту-исследователю — предпочтения по цитированию.
- **Сохраняйте переносимость настроек среды выполнения.** Agent Home подготавливает файлы, которые нужны каждому поддерживаемому инструменту. Сначала просмотрите импорт и выберите, что сохранить.
- <a id="track-and-restore"></a>**Отмените неудачное изменение.** Сохраняйте контрольные точки в локальном Git и восстанавливайте прежние инструкции или навыки без переписывания истории. [Узнайте, что сохраняется](docs/home-workflow.md#track-and-restore).

Каждый Home — это папка на вашем компьютере. Учётная запись Agent Home и работающий сервис не требуются. Сессиями и разрешениями по-прежнему управляет выбранный инструмент агента.

<a id="put-a-home-to-work"></a>

## Примеры применения Home

**Дайте помощнику постоянное задание.** Для помощника по исследованиям запишите, каким источникам доверяете, как следует цитировать ссылки и как выглядит полезная одностраничная справка. В следующей сессии инструкции уже будут доступны, и не придётся вставлять их в каждый чат.

**Перенесите привычную настройку в другой инструмент агента.** Начните с Pi, затем попробуйте Claude Code. Сохраните в Home те же предпочтения по стилю текста, повторно используемые списки проверок и заметки. Каждый инструмент продолжает использовать свою учётную запись и историю чатов.

**Экспериментируйте без потери рабочей конфигурации.** Сохраните текущие инструкции, попробуйте новый список проверок и оставьте его только при положительном эффекте. Если результаты ухудшатся, восстановите предыдущую версию.

<a id="try-it"></a>

<a id="get-started"></a>

## Начало работы

Установив Python 3.11+, Git, `curl` и [`uv`](https://docs.astral.sh/uv/getting-started/installation/), выполните в Bash следующую команду. Клонировать репозиторий или входить в учётную запись модели не нужно:

```bash
curl -fsSL https://raw.githubusercontent.com/soulsteads/soulsteads-agent-home/main/install.sh | bash
```

Установщик добавляет `soulsteads` в вашу учётную запись, не создавая пример Home. Повторно выполните ту же команду, чтобы обновить CLI в стандартном расположении, не изменяя ваши Home. Если он выводит команду `export PATH`, сначала выполните её. Затем создайте собственный Home:

```bash
soulsteads --agents-dir "$HOME/.soulsteads/home/agents" create helper --runtime opencode
```

Отредактируйте `SOUL.md` в `~/.soulsteads/home/agents/helper`, чтобы задать роль агента. После установки OpenCode и авторизации запустите его командой `soulsteads --agents-dir "$HOME/.soulsteads/home/agents" run helper`.

Быстрый старт устанавливает последнюю стабильную версию с GitHub. Проверенная версия v0.4.0 соответствует Homebrew. Для v0.4.0 используйте явно указанный выше каталог агентов; текущий исходный код использует его по умолчанию, без миграции или возврата к старому пути. Проверьте версию командой `soulsteads --version`. В этой версии поддерживаются проверяемый импорт из Hermes, прямой запуск и отклонение черновиков навыков. Дополнительные зависимости функций отдельных сред выполнения описаны в [руководстве по установке](docs/installation.md).

<a id="create-an-agent"></a>
[Требования и другие способы установки](docs/installation.md) · [Создание, редактирование и запуск Home](docs/home-workflow.md)

<a name="set-up-the-source-cli"></a>

[Предпочитаете установку из исходного кода?](docs/advanced-usage.md#set-up-the-source-cli)

<a id="whats-in-a-home"></a>

### Что находится в Home?

- `USER.md`: пустой профиль для ваших предпочтений и привычек работы.
- `SOUL.md`: редактируемая основа для личности и поведения агента.
- `AGENTS.md`: инструкции о том, что читать и как работать.
- `MEMORY.md`: пустая тетрадь для информации, которую агент должен помнить между сессиями.
- `workspace/`: место для входных и выходных данных задач. CLI из исходного кода может [отслеживать выбранные файлы](docs/home-workflow.md#track-and-restore) в локальной истории Git.
- `skills/`: общее место для навыков, включая необязательные стартовые навыки.
- `soulsteads.json`: имя Home, инструмент агента по умолчанию и учёт настроек.
- `LEARNING.md`: указывает, следует ли предлагать или вносить изменения навыков. Обучение изначально отключено.

Новый Home также включает собственные файлы конфигурации всех четырёх поддерживаемых инструментов и первый локальный коммит Git.

<a id="import-from-hermes"></a><a id="import-from-openclaw"></a><a id="sync-into-an-existing-home"></a>

<a id="bring-an-existing-agent"></a>

## Перенос существующего агента

Уже используете [Hermes](docs/hermes-import.md) или [OpenClaw](docs/openclaw-import.md)? Перед импортом просмотрите, какие инструкции, заметки и локальные навыки можно перенести. Сессии и активные интеграции не переносятся. Также можно [предварительно просмотреть обновления существующего Home](docs/source-sync.md).

<a name="review-a-hermes-import"></a>

[Проверьте, что будет перенесено, до импорта.](docs/advanced-usage.md#review-a-hermes-import)

<a id="guides"></a><a id="more-documentation"></a>

<a id="next-steps"></a>

## Дальнейшие шаги

- <a id="install-a-skill"></a><a id="skill-improvement"></a>[Устанавливайте навыки](docs/home-workflow.md#install-and-improve-skills) или [проверяйте, применяйте либо отклоняйте предложенные изменения](docs/skill-review.md).
- <a id="canonical-shared-settings"></a><a id="native-harness-settings"></a><a id="optional-hindsight-memory-tools"></a><a id="inspect-adapter-capabilities"></a>[Настройте инструмент агента](docs/runtimes.md) или изучите [все руководства](docs/guide.md).
- <a id="optional-reach-your-agent-from-chat"></a>[Обращайтесь к агенту из чата](https://github.com/soulsteads/soulsteads-agent-messaging) с помощью отдельного необязательного проекта Agent Messaging.

<a id="configure-and-launch"></a>

<a name="launch-an-installed-client-directly"></a>

[Запустите установленный клиент напрямую, не создавая Home.](docs/advanced-usage.md#launch-an-installed-client-directly)

<a id="know-before-you-start"></a>
Не храните секреты в отслеживаемых файлах и проверяйте импортируемые материалы и сторонние навыки перед использованием. [Безопасность и конфиденциальность](docs/home-workflow.md#safety-and-privacy) объясняет, что остаётся локальным и к чему инструмент агента всё ещё имеет доступ.

<a id="debian-package"></a><a id="development"></a>
[Пакеты Debian](docs/installation.md#debian-package) · [Разработка](docs/home-workflow.md#development)

*Часть [инфраструктуры команд агентов Soulsteads](https://github.com/soulsteads/soulsteads); сопутствующий сервис не требуется.*

<a id="license"></a>

## Лицензия

[Apache 2.0](LICENSE). Информация об авторстве приведена в [NOTICE](NOTICE).

<!-- Soulsteads project concept and direction: Scott Glover (scottgl@gmail.com). -->
