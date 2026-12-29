# Soulsteads Agent Home

🌐 [English](README.md) · [简体中文](README.zh-CN.md) · [Español](README.es.md) · [Português (Brasil)](README.pt-BR.md) · [日本語](README.ja.md) · [Deutsch](README.de.md) · [Bahasa Indonesia](README.id.md) · [Русский](README.ru.md) · [Français](README.fr.md)

Le [README en anglais](README.md) fait foi ; cette traduction peut ne pas intégrer les dernières mises à jour.

<!-- English source: README.md at 3d90d3e32ad7d273faab45782574ece3158b9ca5 (blob 8691004818e7a324c79a8dea891948365f9584de). -->

![Agent Home : gardez votre agent portable](assets/masthead.svg)

**Conservez la configuration de votre agent en changeant d’outil.**

Agent Home conserve les instructions, compétences réutilisables et notes dans un dossier que vous contrôlez. Utilisez-les avec OpenCode, Pi, Codex ou Claude Code sans refaire toute la configuration. Vous utilisez déjà Hermes ou OpenClaw ? Prévisualisez ce qui peut être transféré avant l’import. Les connexions, l’historique des conversations et les intégrations actives restent dans l’outil d’origine.

[Premiers pas](#get-started) · [Importer un agent existant](#import-from-hermes) · [Tous les guides](docs/guide.md)

[![Licence : Apache 2.0](https://img.shields.io/badge/license-Apache%202.0-blue)](LICENSE)
[![Vérifications GitHub Actions](https://github.com/soulsteads/soulsteads-agent-home/actions/workflows/test.yml/badge.svg?branch=main)](https://github.com/soulsteads/soulsteads-agent-home/actions/workflows/test.yml)

<a id="what-you-can-do"></a>

**Par exemple :** placez la liste de contrôle de revue de code de votre équipe dans `AGENTS.md`, donnez à chaque agent son propre Home et enregistrez un point de contrôle dans Git local. Conservez ensuite ces instructions en essayant un autre environnement d’exécution pris en charge.

<a id="why-agent-home"></a>

## Pourquoi Agent Home ?

- **Réutilisez votre façon de travailler.** Donnez à un assistant de programmation une liste de contrôle de revue ou à un agent de recherche vos préférences de citation.
- **Gardez la configuration de l’environnement d’exécution portable.** Agent Home prépare les fichiers attendus par chaque outil pris en charge. Prévisualisez d’abord les imports et choisissez ce que vous voulez conserver.
- <a id="track-and-restore"></a>**Annulez une modification infructueuse.** Enregistrez des points de restauration dans Git local et rétablissez les anciennes instructions ou compétences sans réécrire l’historique. [Découvrez ce qui est enregistré](docs/home-workflow.md#track-and-restore).

Chaque Home est un dossier sur votre machine. Aucun compte Agent Home ni service à exécuter n’est nécessaire. L’outil d’agent choisi continue de gérer les sessions et les autorisations.

<a id="put-a-home-to-work"></a>

## Mettez un Home à l’œuvre

**Donnez à un assistant des consignes permanentes.** Pour un assistant de recherche, notez les sources fiables, la façon de citer les liens et le format d’une synthèse utile d’une page. Démarrez la prochaine session avec ces instructions disponibles au lieu de les coller dans chaque conversation.

**Emportez une configuration familière vers un autre outil d’agent.** Commencez avec Pi, puis essayez Claude Code. Conservez les mêmes préférences rédactionnelles, listes réutilisables et notes dans votre Home. Chaque outil continue d’utiliser son propre compte et son historique de conversations.

**Expérimentez sans perdre une configuration fonctionnelle.** Enregistrez vos instructions actuelles, testez une nouvelle liste de contrôle et ne la conservez que si elle est utile. Si les résultats se dégradent, restaurez la version précédente.

<a id="try-it"></a>

<a id="get-started"></a>

## Premiers pas

Une fois Python 3.11+, Git, `curl` et [`uv`](https://docs.astral.sh/uv/getting-started/installation/) installés, exécutez cette commande dans Bash. Aucun clonage ni connexion à un modèle n’est nécessaire :

```bash
curl -fsSL https://raw.githubusercontent.com/soulsteads/soulsteads-agent-home/main/install.sh | bash
```

Le programme d’installation ajoute `soulsteads` à votre compte sans créer de Home d’exemple. Relancez la même commande pour mettre à jour la CLI installée à l’emplacement par défaut sans modifier vos Homes. S’il affiche une commande `export PATH`, exécutez-la d’abord. Créez ensuite votre propre Home :

```bash
soulsteads --agents-dir "$HOME/.soulsteads/home/agents" create helper --runtime opencode
```

Modifiez `SOUL.md` dans `~/.soulsteads/home/agents/helper` pour attribuer un rôle à votre agent. Une fois OpenCode installé et la connexion établie, lancez-le avec `soulsteads --agents-dir "$HOME/.soulsteads/home/agents" run helper`.

Le démarrage rapide installe la dernière version stable de GitHub. La version vérifiée v0.4.0 correspond à celle de Homebrew. Avec v0.4.0, utilisez le répertoire d’agents explicite indiqué ci-dessus ; le code source actuel l’utilise par défaut, sans migration ni retour à l’ancien emplacement. Exécutez `soulsteads --version` pour confirmer. Cette version inclut les imports Hermes soumis à revue, le lancement direct et le rejet des brouillons de compétences. Consultez le [guide d’installation](docs/installation.md) pour les dépendances facultatives nécessaires aux fonctions propres à chaque environnement d’exécution.

<a id="create-an-agent"></a>
[Prérequis et autres méthodes d’installation](docs/installation.md) · [Créer, modifier et lancer un Home](docs/home-workflow.md)

<a name="set-up-the-source-cli"></a>

[Vous préférez installer depuis les sources ?](docs/advanced-usage.md#set-up-the-source-cli)

<a id="whats-in-a-home"></a>

### Que contient un Home ?

- `USER.md` : un profil vide pour vos préférences et votre manière de travailler.
- `SOUL.md` : un point de départ modifiable pour l’identité et le comportement de l’agent.
- `AGENTS.md` : des instructions indiquant à l’agent quoi lire et comment travailler.
- `MEMORY.md` : un carnet vide pour ce que l’agent doit mémoriser entre les sessions.
- `workspace/` : un espace pour les entrées et sorties des tâches. La CLI issue des sources peut [suivre les fichiers sélectionnés](docs/home-workflow.md#track-and-restore) dans l’historique Git local.
- `skills/` : un espace commun pour les compétences, avec des compétences initiales facultatives.
- `soulsteads.json` : nom du Home, outil d’agent par défaut et suivi des paramètres.
- `LEARNING.md` : indique à l’agent s’il doit proposer ou effectuer des modifications de compétences. L’apprentissage est désactivé au départ.

Un nouveau Home comprend également les fichiers de configuration natifs des quatre outils compatibles et un premier commit Git local.

<a id="import-from-hermes"></a><a id="import-from-openclaw"></a><a id="sync-into-an-existing-home"></a>

<a id="bring-an-existing-agent"></a>

## Importer un agent existant

Vous utilisez déjà [Hermes](docs/hermes-import.md) ou [OpenClaw](docs/openclaw-import.md) ? Prévisualisez les instructions, notes et compétences locales transférables avant l’import. Les sessions et intégrations actives ne sont pas transférées. Vous pouvez aussi [prévisualiser les mises à jour d’un Home existant](docs/source-sync.md).

<a name="review-a-hermes-import"></a>

[Vérifiez les éléments qui seront transférés avant l’import.](docs/advanced-usage.md#review-a-hermes-import)

<a id="guides"></a><a id="more-documentation"></a>

<a id="next-steps"></a>

## Étapes suivantes

- <a id="install-a-skill"></a><a id="skill-improvement"></a>[Installer des compétences](docs/home-workflow.md#install-and-improve-skills) ou [examiner, appliquer ou refuser une modification proposée](docs/skill-review.md).
- <a id="canonical-shared-settings"></a><a id="native-harness-settings"></a><a id="optional-hindsight-memory-tools"></a><a id="inspect-adapter-capabilities"></a>[Configurer votre outil d’agent](docs/runtimes.md) ou consulter [tous les guides](docs/guide.md).
- <a id="optional-reach-your-agent-from-chat"></a>[Joindre votre agent depuis une messagerie](https://github.com/soulsteads/soulsteads-agent-messaging) avec Agent Messaging, un projet distinct et facultatif.

<a id="configure-and-launch"></a>

<a name="launch-an-installed-client-directly"></a>

[Lancez directement un client installé sans créer de Home.](docs/advanced-usage.md#launch-an-installed-client-directly)

<a id="know-before-you-start"></a>
Ne placez pas de secrets dans les fichiers suivis et vérifiez les imports et compétences tierces avant de les utiliser. [Sécurité et confidentialité](docs/home-workflow.md#safety-and-privacy) explique ce qui reste local et ce à quoi votre outil d’agent a toujours accès.

<a id="debian-package"></a><a id="development"></a>
[Paquets Debian](docs/installation.md#debian-package) · [Développement](docs/home-workflow.md#development)

*Fait partie de [l’infrastructure Soulsteads pour équipes d’agents](https://github.com/soulsteads/soulsteads) ; aucun service complémentaire n’est requis.*

<a id="license"></a>

## Licence

[Apache 2.0](LICENSE). Consultez [NOTICE](NOTICE) pour les mentions d’attribution.

<!-- Soulsteads project concept and direction: Scott Glover (scottgl@gmail.com). -->
