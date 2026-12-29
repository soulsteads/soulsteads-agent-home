# Soulsteads Agent Home

🌐 [English](README.md) · [简体中文](README.zh-CN.md) · [Español](README.es.md) · [Português (Brasil)](README.pt-BR.md) · [日本語](README.ja.md) · [Deutsch](README.de.md) · [Bahasa Indonesia](README.id.md) · [Русский](README.ru.md) · [Français](README.fr.md)

El [README en inglés](README.md) es la referencia oficial; esta traducción puede tardar en incorporar actualizaciones.

<!-- English source: README.md at 3d90d3e32ad7d273faab45782574ece3158b9ca5 (blob 8691004818e7a324c79a8dea891948365f9584de). -->

![Agent Home: conserva la portabilidad de tu agente](assets/masthead.svg)

**Conserva la configuración de tu agente al cambiar de herramienta.**

Agent Home guarda las instrucciones, habilidades reutilizables y notas en una carpeta que tú controlas. Úsalas con OpenCode, Pi, Codex o Claude Code sin volver a configurar todo. ¿Ya usas Hermes u OpenClaw? Previsualiza qué puedes trasladar antes de importar. El inicio de sesión, el historial de conversaciones y las integraciones activas se quedan en la herramienta original.

[Primeros pasos](#get-started) · [Traer un agente existente](#import-from-hermes) · [Todas las guías](docs/guide.md)

[![Licencia: Apache 2.0](https://img.shields.io/badge/license-Apache%202.0-blue)](LICENSE)
[![Comprobaciones de GitHub Actions](https://github.com/soulsteads/soulsteads-agent-home/actions/workflows/test.yml/badge.svg?branch=main)](https://github.com/soulsteads/soulsteads-agent-home/actions/workflows/test.yml)

<a id="what-you-can-do"></a>

**Por ejemplo:** coloca la lista de revisión de código de tu equipo en `AGENTS.md`, da a cada agente su propio Home y guarda un punto de control en Git local. Conserva esas instrucciones cuando pruebes otro entorno de ejecución compatible.

<a id="why-agent-home"></a>

## ¿Por qué Agent Home?

- **Reutiliza tu forma de trabajar.** Dale a un asistente de programación una lista de revisión o a un agente de investigación tus preferencias de citación.
- **Mantén portable la configuración del entorno de ejecución.** Agent Home prepara los archivos que espera cada herramienta compatible. Previsualiza las importaciones y elige primero qué conservar.
- <a id="track-and-restore"></a>**Deshaz un cambio que no funcionó.** Guarda puntos de control en Git local y restaura instrucciones o habilidades anteriores sin reescribir el historial. [Consulta qué se guarda](docs/home-workflow.md#track-and-restore).

Cada Home es una carpeta en tu equipo. No necesitas una cuenta de Agent Home ni ejecutar un servicio. La herramienta de agente elegida sigue gestionando las sesiones y los permisos.

<a id="put-a-home-to-work"></a>

## Pon un Home a trabajar

**Dale a un asistente instrucciones permanentes.** Para un asistente de investigación, anota en qué fuentes confías, cómo quieres citar los enlaces y cómo debe ser un informe útil de una página. Inicia la próxima sesión con esas instrucciones ya disponibles en lugar de pegarlas en cada chat.

**Lleva una configuración conocida a otra herramienta de agente.** Empieza con Pi y después prueba Claude Code. Mantén las mismas preferencias de escritura, listas reutilizables y notas en tu Home. Cada herramienta sigue utilizando su propia cuenta e historial de chat.

**Experimenta sin perder una configuración que funciona.** Guarda tus instrucciones actuales, prueba una nueva lista de revisión y consérvala solo si ayuda. Si los resultados empeoran, restaura la versión anterior.

<a id="try-it"></a>

<a id="get-started"></a>

## Primeros pasos

Con Python 3.11+, Git, `curl` y [`uv`](https://docs.astral.sh/uv/getting-started/installation/) instalados, ejecuta esto en Bash. No es necesario clonar ni iniciar sesión en un modelo:

```bash
curl -fsSL https://raw.githubusercontent.com/soulsteads/soulsteads-agent-home/main/install.sh | bash
```

El instalador añade `soulsteads` a tu cuenta sin crear un Home de ejemplo. Ejecuta el mismo comando otra vez para actualizar la CLI instalada en la ubicación predeterminada sin modificar tus Homes. Si muestra un comando `export PATH`, ejecútalo primero. Después crea tu propio Home:

```bash
soulsteads --agents-dir "$HOME/.soulsteads/home/agents" create helper --runtime opencode
```

Edita `SOUL.md` en `~/.soulsteads/home/agents/helper` para asignar un rol al agente. Una vez instalado OpenCode y con la sesión iniciada, arráncalo con `soulsteads --agents-dir "$HOME/.soulsteads/home/agents" run helper`.

La guía rápida instala la última versión estable de GitHub. La versión verificada v0.4.0 coincide con Homebrew. Con v0.4.0, usa el directorio de agentes explícito indicado arriba; el código fuente actual lo usa de forma predeterminada, sin migración ni rutas alternativas antiguas. Ejecuta `soulsteads --version` para confirmarlo. Esta versión incluye importaciones de Hermes revisadas, inicio directo y rechazo de borradores de habilidades. Consulta la [guía de instalación](docs/installation.md) para conocer las dependencias opcionales de las funciones específicas de cada entorno de ejecución.

<a id="create-an-agent"></a>
[Requisitos y otras formas de instalación](docs/installation.md) · [Crear, editar e iniciar un Home](docs/home-workflow.md)

<a name="set-up-the-source-cli"></a>

[¿Prefieres instalar desde el código fuente?](docs/advanced-usage.md#set-up-the-source-cli)

<a id="whats-in-a-home"></a>

### ¿Qué contiene un Home?

- `USER.md`: un perfil vacío para tus preferencias y tu forma de trabajar.
- `SOUL.md`: un punto de partida editable para la identidad y el comportamiento del agente.
- `AGENTS.md`: instrucciones sobre qué leer y cómo trabajar.
- `MEMORY.md`: un cuaderno vacío para lo que quieres que el agente recuerde entre sesiones.
- `workspace/`: espacio para entradas y resultados de tareas. La CLI desde el código fuente puede [registrar archivos seleccionados](docs/home-workflow.md#track-and-restore) en el historial local de Git.
- `skills/`: un lugar compartido para habilidades, con habilidades iniciales opcionales.
- `soulsteads.json`: nombre del Home, herramienta de agente predeterminada y registro de la configuración.
- `LEARNING.md`: indica al agente si debe sugerir o realizar cambios en habilidades. El aprendizaje está desactivado al inicio.

Un Home nuevo también incluye archivos de configuración nativos para las cuatro herramientas compatibles y un primer commit local de Git.

<a id="import-from-hermes"></a><a id="import-from-openclaw"></a><a id="sync-into-an-existing-home"></a>

<a id="bring-an-existing-agent"></a>

## Traer un agente existente

¿Ya usas [Hermes](docs/hermes-import.md) u [OpenClaw](docs/openclaw-import.md)? Antes de importar, previsualiza qué instrucciones, notas y habilidades locales pueden trasladarse. Las sesiones y las integraciones activas no se trasladan. También puedes [previsualizar actualizaciones de un Home existente](docs/source-sync.md).

<a name="review-a-hermes-import"></a>

[Revisa qué se trasladará antes de importar.](docs/advanced-usage.md#review-a-hermes-import)

<a id="guides"></a><a id="more-documentation"></a>

<a id="next-steps"></a>

## Próximos pasos

- <a id="install-a-skill"></a><a id="skill-improvement"></a>[Instalar habilidades](docs/home-workflow.md#install-and-improve-skills) o [revisar, aplicar o rechazar un cambio propuesto](docs/skill-review.md).
- <a id="canonical-shared-settings"></a><a id="native-harness-settings"></a><a id="optional-hindsight-memory-tools"></a><a id="inspect-adapter-capabilities"></a>[Configurar tu herramienta de agente](docs/runtimes.md) o consultar [todas las guías](docs/guide.md).
- <a id="optional-reach-your-agent-from-chat"></a>[Contacta con tu agente desde el chat](https://github.com/soulsteads/soulsteads-agent-messaging) con Agent Messaging, un proyecto independiente y opcional.

<a id="configure-and-launch"></a>

<a name="launch-an-installed-client-directly"></a>

[Inicia directamente un cliente instalado sin crear un Home.](docs/advanced-usage.md#launch-an-installed-client-directly)

<a id="know-before-you-start"></a>
No guardes secretos en archivos bajo seguimiento y revisa las importaciones y habilidades de terceros antes de usarlas. [Seguridad y privacidad](docs/home-workflow.md#safety-and-privacy) explica qué permanece local y a qué puede seguir accediendo tu herramienta de agente.

<a id="debian-package"></a><a id="development"></a>
[Paquetes Debian](docs/installation.md#debian-package) · [Desarrollo](docs/home-workflow.md#development)

*Parte de la [infraestructura de equipos de agentes Soulsteads](https://github.com/soulsteads/soulsteads); no requiere ningún servicio complementario.*

<a id="license"></a>

## Licencia

[Apache 2.0](LICENSE). Consulta [NOTICE](NOTICE) para la atribución.

<!-- Soulsteads project concept and direction: Scott Glover (scottgl@gmail.com). -->
