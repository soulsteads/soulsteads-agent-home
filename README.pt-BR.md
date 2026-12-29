# Soulsteads Agent Home

🌐 [English](README.md) · [简体中文](README.zh-CN.md) · [Español](README.es.md) · [Português (Brasil)](README.pt-BR.md) · [日本語](README.ja.md) · [Deutsch](README.de.md) · [Bahasa Indonesia](README.id.md) · [Русский](README.ru.md) · [Français](README.fr.md)

O [README em inglês](README.md) é a referência oficial; esta tradução pode não acompanhar todas as atualizações.

<!-- English source: README.md at 3d90d3e32ad7d273faab45782574ece3158b9ca5 (blob 8691004818e7a324c79a8dea891948365f9584de). -->

![Agent Home: mantenha seu agente portátil](assets/masthead.svg)

**Mantenha a configuração do seu agente ao trocar de ferramenta.**

Agent Home guarda instruções, habilidades reutilizáveis e anotações em uma pasta que você controla. Use-as com OpenCode, Pi, Codex ou Claude Code sem reconstruir a configuração. Já usa Hermes ou OpenClaw? Veja o que pode ser transferido antes de importar. Logins, histórico de conversas e integrações ativas permanecem na ferramenta original.

[Primeiros passos](#get-started) · [Traga um agente existente](#import-from-hermes) · [Todos os guias](docs/guide.md)

[![Licença: Apache 2.0](https://img.shields.io/badge/license-Apache%202.0-blue)](LICENSE)
[![Verificações do GitHub Actions](https://github.com/soulsteads/soulsteads-agent-home/actions/workflows/test.yml/badge.svg?branch=main)](https://github.com/soulsteads/soulsteads-agent-home/actions/workflows/test.yml)

<a id="what-you-can-do"></a>

**Por exemplo:** coloque a lista de revisão de código da sua equipe em `AGENTS.md`, dê a cada agente seu próprio Home e salve um ponto de controle no Git local. Depois, mantenha essas instruções ao experimentar outro runtime compatível.

<a id="why-agent-home"></a>

## Por que Agent Home?

- **Reutilize sua maneira de trabalhar.** Dê a um assistente de programação uma lista de revisão ou a um agente de pesquisa suas preferências de citação.
- **Mantenha a configuração do runtime portátil.** Agent Home prepara os arquivos esperados por cada ferramenta compatível. Pré-visualize a importação e escolha primeiro o que manter.
- <a id="track-and-restore"></a>**Desfaça uma mudança que não deu certo.** Salve pontos de controle no Git local e restaure instruções ou habilidades anteriores sem reescrever o histórico. [Veja o que é salvo](docs/home-workflow.md#track-and-restore).

Cada Home é uma pasta no seu computador. Não é preciso ter uma conta no Agent Home nem executar um serviço. A ferramenta de agente escolhida continua gerenciando sessões e permissões.

<a id="put-a-home-to-work"></a>

## Coloque um Home em prática

**Dê instruções permanentes a um assistente.** Para um assistente de pesquisa, registre as fontes em que confia, como deseja citar links e o formato de um relatório útil de uma página. Comece a próxima sessão com essas instruções disponíveis em vez de colá-las em cada conversa.

**Leve uma configuração familiar a outra ferramenta de agentes.** Comece com Pi e depois experimente Claude Code. Mantenha as mesmas preferências de escrita, listas reutilizáveis e anotações no seu Home. Cada ferramenta continua usando sua própria conta e histórico de conversas.

**Experimente sem perder uma configuração que funciona.** Salve as instruções atuais, teste uma nova lista de revisão e mantenha-a somente se ajudar. Se os resultados piorarem, restaure a versão anterior.

<a id="try-it"></a>

<a id="get-started"></a>

## Primeiros passos

Com Python 3.11+, Git, `curl` e [`uv`](https://docs.astral.sh/uv/getting-started/installation/) instalados, execute o seguinte no Bash. Não é necessário clonar nem fazer login em um modelo:

```bash
curl -fsSL https://raw.githubusercontent.com/soulsteads/soulsteads-agent-home/main/install.sh | bash
```

O instalador adiciona `soulsteads` à sua conta sem criar um Home de exemplo. Execute o mesmo comando novamente para atualizar a CLI instalada no local padrão sem alterar seus Homes. Caso mostre um comando `export PATH`, execute-o primeiro. Em seguida, crie seu próprio Home:

```bash
soulsteads --agents-dir "$HOME/.soulsteads/home/agents" create helper --runtime opencode
```

Edite `SOUL.md` em `~/.soulsteads/home/agents/helper` para definir uma função para o agente. Depois de instalar o OpenCode e fazer login, inicie-o com `soulsteads --agents-dir "$HOME/.soulsteads/home/agents" run helper`.

O início rápido instala a versão estável mais recente do GitHub. A versão verificada v0.4.0 corresponde à do Homebrew. Com a v0.4.0, use o diretório de agentes explícito acima; o código-fonte atual o usa por padrão, sem migração nem retorno ao caminho antigo. Execute `soulsteads --version` para confirmar. Esta versão inclui importações revisadas do Hermes, inicialização direta e rejeição de rascunhos de habilidades. Consulte o [guia de instalação](docs/installation.md) para dependências opcionais de recursos específicos do ambiente de execução.

<a id="create-an-agent"></a>
[Requisitos e outras formas de instalar](docs/installation.md) · [Crie, edite e inicie um Home](docs/home-workflow.md)

<a name="set-up-the-source-cli"></a>

[Prefere instalar a partir do código-fonte?](docs/advanced-usage.md#set-up-the-source-cli)

<a id="whats-in-a-home"></a>

### O que há em um Home?

- `USER.md`: perfil em branco para suas preferências e sua maneira de trabalhar.
- `SOUL.md`: ponto de partida editável para a identidade e o comportamento do agente.
- `AGENTS.md`: instruções que dizem ao agente o que ler e como trabalhar.
- `MEMORY.md`: caderno em branco para o que deseja que o agente lembre entre sessões.
- `workspace/`: local para entradas e saídas de tarefas. A CLI compilada do código-fonte pode [rastrear arquivos selecionados](docs/home-workflow.md#track-and-restore) no histórico local do Git.
- `skills/`: local compartilhado para habilidades, com habilidades iniciais opcionais.
- `soulsteads.json`: nome do Home, ferramenta de agente padrão e registro das configurações.
- `LEARNING.md`: informa ao agente se deve sugerir ou fazer alterações em habilidades. O aprendizado começa desativado.

Um novo Home também inclui arquivos de configuração nativos das quatro ferramentas compatíveis e um primeiro commit local do Git.

<a id="import-from-hermes"></a><a id="import-from-openclaw"></a><a id="sync-into-an-existing-home"></a>

<a id="bring-an-existing-agent"></a>

## Traga um agente existente

Já usa [Hermes](docs/hermes-import.md) ou [OpenClaw](docs/openclaw-import.md)? Veja quais instruções, anotações e habilidades locais podem ser trazidas antes de importar. Sessões e integrações ativas ficam para trás. Você também pode [pré-visualizar atualizações de um Home existente](docs/source-sync.md).

<a name="review-a-hermes-import"></a>

[Revise o que será trazido antes de importar.](docs/advanced-usage.md#review-a-hermes-import)

<a id="guides"></a><a id="more-documentation"></a>

<a id="next-steps"></a>

## Próximos passos

- <a id="install-a-skill"></a><a id="skill-improvement"></a>[Instale habilidades](docs/home-workflow.md#install-and-improve-skills) ou [revise, aplique ou rejeite uma mudança proposta](docs/skill-review.md).
- <a id="canonical-shared-settings"></a><a id="native-harness-settings"></a><a id="optional-hindsight-memory-tools"></a><a id="inspect-adapter-capabilities"></a>[Configure sua ferramenta de agente](docs/runtimes.md) ou consulte [todos os guias](docs/guide.md).
- <a id="optional-reach-your-agent-from-chat"></a>[Acesse seu agente pelo chat](https://github.com/soulsteads/soulsteads-agent-messaging) com o Agent Messaging, um projeto separado e opcional.

<a id="configure-and-launch"></a>

<a name="launch-an-installed-client-directly"></a>

[Inicie diretamente um cliente instalado sem criar um Home.](docs/advanced-usage.md#launch-an-installed-client-directly)

<a id="know-before-you-start"></a>
Mantenha segredos fora dos arquivos rastreados e revise importações e habilidades de terceiros antes de usá-las. [Segurança e privacidade](docs/home-workflow.md#safety-and-privacy) explica o que permanece local e o que sua ferramenta de agente ainda pode acessar.

<a id="debian-package"></a><a id="development"></a>
[Pacotes Debian](docs/installation.md#debian-package) · [Desenvolvimento](docs/home-workflow.md#development)

*Parte da [infraestrutura de equipes de agentes Soulsteads](https://github.com/soulsteads/soulsteads); nenhum serviço complementar é necessário.*

<a id="license"></a>

## Licença

[Apache 2.0](LICENSE). Consulte [NOTICE](NOTICE) para atribuição.

<!-- Soulsteads project concept and direction: Scott Glover (scottgl@gmail.com). -->
