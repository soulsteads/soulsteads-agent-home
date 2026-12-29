# Soulsteads Agent Home

🌐 [English](README.md) · [简体中文](README.zh-CN.md) · [Español](README.es.md) · [Português (Brasil)](README.pt-BR.md) · [日本語](README.ja.md) · [Deutsch](README.de.md) · [Bahasa Indonesia](README.id.md) · [Русский](README.ru.md) · [Français](README.fr.md)

Die [englische README](README.md) ist maßgeblich; diese Übersetzung kann bei Aktualisierungen hinterherhinken.

<!-- English source: README.md at 3d90d3e32ad7d273faab45782574ece3158b9ca5 (blob 8691004818e7a324c79a8dea891948365f9584de). -->

![Agent Home: Agenten portabel halten](assets/masthead.svg)

**Behalte die Einrichtung deines Agenten beim Werkzeugwechsel.**

Agent Home bewahrt Anweisungen, wiederverwendbare Skills und Notizen in einem Ordner auf, den du kontrollierst. Nutze sie mit OpenCode, Pi, Codex oder Claude Code, ohne die Einrichtung neu aufzubauen. Nutzt du bereits Hermes oder OpenClaw? Prüfe vor dem Import, was übernommen werden kann. Anmeldungen, Gesprächsverlauf und aktive Integrationen bleiben beim ursprünglichen Werkzeug.

[Erste Schritte](#get-started) · [Bestehenden Agenten übernehmen](#import-from-hermes) · [Alle Anleitungen](docs/guide.md)

[![Lizenz: Apache 2.0](https://img.shields.io/badge/license-Apache%202.0-blue)](LICENSE)
[![GitHub Actions-Prüfungen](https://github.com/soulsteads/soulsteads-agent-home/actions/workflows/test.yml/badge.svg?branch=main)](https://github.com/soulsteads/soulsteads-agent-home/actions/workflows/test.yml)

<a id="what-you-can-do"></a>

**Zum Beispiel:** Lege die Code-Review-Checkliste deines Teams in `AGENTS.md` ab, gib jedem Agenten ein eigenes Home und speichere einen Zwischenstand in lokalem Git. Behalte diese Anweisungen, wenn du später eine andere unterstützte Laufzeit ausprobierst.

<a id="why-agent-home"></a>

## Warum Agent Home?

- **Verwende deine Arbeitsweise erneut.** Gib einer Programmierhilfe eine Review-Checkliste oder einem Recherche-Agenten deine Zitierpräferenzen.
- **Halte die Laufzeiteinrichtung portabel.** Agent Home bereitet die von jedem unterstützten Werkzeug erwarteten Dateien vor. Prüfe Importe in der Vorschau und wähle zuerst aus, was du behalten möchtest.
- <a id="track-and-restore"></a>**Mach eine misslungene Änderung rückgängig.** Speichere Zwischenstände in lokalem Git und stelle frühere Anweisungen oder Fähigkeiten wieder her, ohne den Verlauf umzuschreiben. [Erfahre, was gespeichert wird](docs/home-workflow.md#track-and-restore).

Jedes Home ist ein Ordner auf deinem Rechner. Weder ein Agent-Home-Konto noch ein laufender Dienst ist nötig. Dein gewähltes Agentenwerkzeug verwaltet weiterhin die Sitzungen und kontrolliert die Berechtigungen.

<a id="put-a-home-to-work"></a>

## Ein Home in der Praxis

**Gib einem Assistenten einen dauerhaften Arbeitsauftrag.** Halte für eine Recherchehilfe fest, welchen Quellen du vertraust, wie Links zitiert werden sollen und wie eine nützliche einseitige Zusammenfassung aussieht. In der nächsten Sitzung stehen diese Anweisungen bereit, ohne dass du sie erneut einfügen musst.

**Übernimm eine vertraute Einrichtung in ein anderes Agentenwerkzeug.** Beginne mit Pi und probiere später Claude Code aus. Behalte dieselben Schreibpräferenzen, wiederverwendbaren Checklisten und Notizen in deinem Home. Jedes Werkzeug verwendet weiterhin sein eigenes Konto und seinen Chatverlauf.

**Experimentiere, ohne eine funktionierende Einrichtung zu verlieren.** Speichere deine aktuellen Anweisungen, teste eine neue Review-Checkliste und behalte sie nur, wenn sie hilft. Werden die Ergebnisse schlechter, stelle die frühere Version wieder her.

<a id="try-it"></a>

<a id="get-started"></a>

## Erste Schritte

Installiere Python 3.11+, Git, `curl` und [`uv`](https://docs.astral.sh/uv/getting-started/installation/) und führe Folgendes in Bash aus. Weder Klonen noch eine Modellanmeldung sind nötig:

```bash
curl -fsSL https://raw.githubusercontent.com/soulsteads/soulsteads-agent-home/main/install.sh | bash
```

Der Installer fügt deinem Benutzerkonto `soulsteads` hinzu, ohne ein Beispiel-Home anzulegen. Führe denselben Befehl erneut aus, um die standardmäßig vom Installer verwaltete CLI zu aktualisieren, ohne deine Homes zu verändern. Wird ein Befehl `export PATH` angezeigt, führe ihn zuerst aus. Erstelle anschließend dein eigenes Home:

```bash
soulsteads --agents-dir "$HOME/.soulsteads/home/agents" create helper --runtime opencode
```

Bearbeite `SOUL.md` in `~/.soulsteads/home/agents/helper`, um deinem Agenten eine Rolle zu geben. Sobald OpenCode installiert ist und du angemeldet bist, starte es mit `soulsteads --agents-dir "$HOME/.soulsteads/home/agents" run helper`.

Der Schnellstart installiert die neueste stabile GitHub-Version. Die geprüfte Version v0.4.0 entspricht Homebrew. Verwende bei v0.4.0 das oben angegebene explizite Agentenverzeichnis; der aktuelle Quellcode verwendet es standardmäßig, ohne Migration oder Rückfall auf alte Pfade. Überprüfe dies mit `soulsteads --version`. Diese Version umfasst geprüfte Hermes-Importe, direkten Start und das Ablehnen von Fähigkeitsentwürfen. Optionale Abhängigkeiten für laufzeitspezifische Funktionen findest du in der [Installationsanleitung](docs/installation.md).

<a id="create-an-agent"></a>
[Voraussetzungen und alternative Installationswege](docs/installation.md) · [Home erstellen, bearbeiten und starten](docs/home-workflow.md)

<a name="set-up-the-source-cli"></a>

[Lieber aus dem Quellcode installieren?](docs/advanced-usage.md#set-up-the-source-cli)

<a id="whats-in-a-home"></a>

### Was enthält ein Home?

- `USER.md`: ein leeres Profil für deine Vorlieben und Arbeitsweise.
- `SOUL.md`: ein bearbeitbarer Ausgangspunkt für Identität und Verhalten deines Agenten.
- `AGENTS.md`: Anweisungen, was der Agent lesen und wie er arbeiten soll.
- `MEMORY.md`: ein leeres Notizbuch für Informationen, an die sich der Agent sitzungsübergreifend erinnern soll.
- `workspace/`: ein Ort für Ein- und Ausgaben von Aufgaben. Die CLI aus dem Quellcode kann [ausgewählte Dateien](docs/home-workflow.md#track-and-restore) im lokalen Git-Verlauf verfolgen.
- `skills/`: ein gemeinsamer Ort für Fähigkeiten mit optionalen Einsteiger-Skills.
- `soulsteads.json`: Name des Home, Standard-Agentenwerkzeug und Verwaltungsinformationen zur Konfiguration.
- `LEARNING.md`: legt fest, ob der Agent Änderungen an Skills vorschlagen oder vornehmen soll. Lernen ist zunächst deaktiviert.

Ein neues Home enthält außerdem native Konfigurationsdateien für alle vier unterstützten Werkzeuge und einen ersten lokalen Git-Commit.

<a id="import-from-hermes"></a><a id="import-from-openclaw"></a><a id="sync-into-an-existing-home"></a>

<a id="bring-an-existing-agent"></a>

## Bestehenden Agenten übernehmen

Nutzt du bereits [Hermes](docs/hermes-import.md) oder [OpenClaw](docs/openclaw-import.md)? Prüfe vor dem Import, welche Anweisungen, Notizen und lokalen Fähigkeiten übernommen werden können. Sitzungen und aktive Integrationen bleiben zurück. Du kannst auch [Aktualisierungen für ein vorhandenes Home vorab prüfen](docs/source-sync.md).

<a name="review-a-hermes-import"></a>

[Prüfe vor dem Import, was übernommen wird.](docs/advanced-usage.md#review-a-hermes-import)

<a id="guides"></a><a id="more-documentation"></a>

<a id="next-steps"></a>

## Nächste Schritte

- <a id="install-a-skill"></a><a id="skill-improvement"></a>[Skills installieren](docs/home-workflow.md#install-and-improve-skills) oder [vorgeschlagene Änderungen prüfen, anwenden oder ablehnen](docs/skill-review.md).
- <a id="canonical-shared-settings"></a><a id="native-harness-settings"></a><a id="optional-hindsight-memory-tools"></a><a id="inspect-adapter-capabilities"></a>[Agentenwerkzeug konfigurieren](docs/runtimes.md) oder [alle Anleitungen](docs/guide.md) ansehen.
- <a id="optional-reach-your-agent-from-chat"></a>[Erreiche deinen Agenten per Chat](https://github.com/soulsteads/soulsteads-agent-messaging) mit dem eigenständigen, optionalen Projekt Agent Messaging.

<a id="configure-and-launch"></a>

<a name="launch-an-installed-client-directly"></a>

[Starte einen installierten Client direkt, ohne ein Home anzulegen.](docs/advanced-usage.md#launch-an-installed-client-directly)

<a id="know-before-you-start"></a>
Speichere keine Geheimnisse in verfolgten Dateien und prüfe Importe und Skills von Drittanbietern vor ihrer Nutzung. [Sicherheit und Datenschutz](docs/home-workflow.md#safety-and-privacy) erläutert, was lokal bleibt und worauf dein Agentenwerkzeug weiterhin zugreifen kann.

<a id="debian-package"></a><a id="development"></a>
[Debian-Pakete](docs/installation.md#debian-package) · [Entwicklung](docs/home-workflow.md#development)

*Teil der [Soulsteads-Infrastruktur für Agententeams](https://github.com/soulsteads/soulsteads); kein zusätzlicher Dienst erforderlich.*

<a id="license"></a>

## Lizenz

[Apache 2.0](LICENSE). Hinweise zur Namensnennung findest du in [NOTICE](NOTICE).

<!-- Soulsteads project concept and direction: Scott Glover (scottgl@gmail.com). -->
