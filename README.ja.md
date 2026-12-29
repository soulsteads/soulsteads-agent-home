# Soulsteads Agent Home

🌐 [English](README.md) · [简体中文](README.zh-CN.md) · [Español](README.es.md) · [Português (Brasil)](README.pt-BR.md) · [日本語](README.ja.md) · [Deutsch](README.de.md) · [Bahasa Indonesia](README.id.md) · [Русский](README.ru.md) · [Français](README.fr.md)

[英語版 README](README.md) が正式な参照先です。翻訳への更新反映が遅れることがあります。

<!-- English source: README.md at 3d90d3e32ad7d273faab45782574ece3158b9ca5 (blob 8691004818e7a324c79a8dea891948365f9584de). -->

![Agent Home：エージェントの設定を持ち運ぶ](assets/masthead.svg)

**ツールを切り替えてもエージェントの設定を維持しましょう。**

Agent Home は指示、再利用可能なスキル、メモを自分で管理できるフォルダーに保持します。OpenCode、Pi、Codex、Claude Code で設定を作り直さずに再利用できます。すでに Hermes や OpenClaw を使用していますか？インポート前に移行可能なものを確認してください。ログイン情報、会話履歴、稼働中の連携は元のツールに残ります。

[はじめに](#get-started) · [既存のエージェントを移行する](#import-from-hermes) · [すべてのガイド](docs/guide.md)

[![ライセンス：Apache 2.0](https://img.shields.io/badge/license-Apache%202.0-blue)](LICENSE)
[![GitHub Actions のチェック](https://github.com/soulsteads/soulsteads-agent-home/actions/workflows/test.yml/badge.svg?branch=main)](https://github.com/soulsteads/soulsteads-agent-home/actions/workflows/test.yml)

<a id="what-you-can-do"></a>

**例：** チームのコードレビューチェックリストを `AGENTS.md` に入れ、各エージェントに専用の Home を用意し、ローカル Git にチェックポイントを保存します。後で別の対応ランタイムを試す際にも同じ指示を保持できます。

<a id="why-agent-home"></a>

## Agent Home を選ぶ理由

- **自分の作業方法を再利用する。** コーディングアシスタントにレビューチェックリストを渡したり、調査エージェントに引用方法の好みを伝えたりできます。
- **ランタイム設定を持ち運べるようにする。** Agent Home は各対応ツールに必要なファイルを用意します。先にインポート内容をプレビューし、残すものを選んでください。
- <a id="track-and-restore"></a>**うまくいかなかった変更を取り消す。** ローカル Git にチェックポイントを保存し、履歴を書き換えることなく以前の指示やスキルに戻せます。[保存される内容を確認する](docs/home-workflow.md#track-and-restore)。

Home はそれぞれ自分のマシン上のフォルダーです。Agent Home のアカウントも常駐サービスも不要です。セッションや権限は引き続き選択したエージェントツールが管理します。

<a id="put-a-home-to-work"></a>

## Home の活用例

**アシスタントに継続的な作業指針を与える。** 調査アシスタントには、信頼する情報源、リンクの引用方法、役立つ1ページの要約の形式を書いておきます。次のセッションではチャットに毎回貼り付けることなく指示を利用できます。

**使い慣れた設定を別のエージェントツールに持ち込む。** まず Pi を使い、後から Claude Code を試しましょう。文章の好み、再利用可能なチェックリスト、メモは Home に残します。ツールごとのアカウントとチャット履歴はそのままです。

**使える設定を失わずに試行錯誤する。** 現在の指示を保存し、新しいレビューチェックリストを試して、役立つ場合だけ残しましょう。結果が悪化したら前の版に戻せます。

<a id="try-it"></a>

<a id="get-started"></a>

## はじめに

Python 3.11+、Git、`curl`、[`uv`](https://docs.astral.sh/uv/getting-started/installation/) をインストールしてから、Bash で次を実行します。リポジトリのクローンやモデルへのログインは不要です。

```bash
curl -fsSL https://raw.githubusercontent.com/soulsteads/soulsteads-agent-home/main/install.sh | bash
```

インストーラーはサンプル Home を作成せず、ユーザーアカウントに `soulsteads` を追加します。 同じコマンドを再実行すると、既存の Home を変更せずに既定のインストール先の CLI を更新できます。`export PATH` コマンドが表示されたら、先に実行してください。その後、自分の Home を作成します。

```bash
soulsteads --agents-dir "$HOME/.soulsteads/home/agents" create helper --runtime opencode
```

`~/.soulsteads/home/agents/helper` にある `SOUL.md` を編集して、エージェントの役割を設定します。OpenCode をインストールしてログインしたら、`soulsteads --agents-dir "$HOME/.soulsteads/home/agents" run helper` で起動します。

クイックスタートでは GitHub の最新安定版をインストールします。確認済みの v0.4.0 は Homebrew と同じリリースです。v0.4.0 では上記のエージェントディレクトリを明示的に指定してください。現在のソースでは移行や旧パスへのフォールバックなしで、それが既定値になります。`soulsteads --version` で確認できます。このリリースにはレビュー済み Hermes インポート、直接起動、スキルの変更案の却下が含まれます。ランタイム固有の機能で必要になる任意の依存関係については[インストールガイド](docs/installation.md)を参照してください。

<a id="create-an-agent"></a>
[必要なものとその他のインストール方法](docs/installation.md) · [Home の作成、編集、起動](docs/home-workflow.md)

<a name="set-up-the-source-cli"></a>

[ソースからインストールしますか？](docs/advanced-usage.md#set-up-the-source-cli)

<a id="whats-in-a-home"></a>

### Home の内容

- `USER.md`：好みや作業スタイルを記録する空のプロフィール。
- `SOUL.md`：エージェントの個性や振る舞いを設定する編集可能な出発点。
- `AGENTS.md`：何を読んでどう作業するかをエージェントに伝える指示。
- `MEMORY.md`：セッションをまたいで覚えてほしい情報を記録する空のノート。
- `workspace/`：タスクの入力と出力を保存する場所。ソース版 CLI ではローカル Git 履歴で[選択したファイルを追跡](docs/home-workflow.md#track-and-restore)できます。
- `skills/`：スキルの共有場所。任意のスタータースキルも用意されています。
- `soulsteads.json`：Home 名、既定のエージェントツール、設定の管理情報。
- `LEARNING.md`：スキルの変更を提案または実施するかどうかの指示。学習機能は初期状態では無効です。

新しい Home には、対応する4つのツールすべてのネイティブ設定ファイルと最初のローカル Git コミットも含まれます。

<a id="import-from-hermes"></a><a id="import-from-openclaw"></a><a id="sync-into-an-existing-home"></a>

<a id="bring-an-existing-agent"></a>

## 既存のエージェントを移行する

すでに [Hermes](docs/hermes-import.md) や [OpenClaw](docs/openclaw-import.md) を使用していますか？インポートの前に移行可能な指示、メモ、ローカルスキルを確認できます。セッションや稼働中の連携は移行されません。[既存の Home への更新をプレビュー](docs/source-sync.md)することもできます。

<a name="review-a-hermes-import"></a>

[インポートする前に移行内容を確認する。](docs/advanced-usage.md#review-a-hermes-import)

<a id="guides"></a><a id="more-documentation"></a>

<a id="next-steps"></a>

## 次のステップ

- <a id="install-a-skill"></a><a id="skill-improvement"></a>[スキルをインストールする](docs/home-workflow.md#install-and-improve-skills)、または[変更案を確認、適用、却下する](docs/skill-review.md)。
- <a id="canonical-shared-settings"></a><a id="native-harness-settings"></a><a id="optional-hindsight-memory-tools"></a><a id="inspect-adapter-capabilities"></a>[エージェントツールの設定](docs/runtimes.md)、または[すべてのガイド](docs/guide.md)を確認する。
- <a id="optional-reach-your-agent-from-chat"></a>独立した任意のプロジェクト Agent Messaging を使用して、[チャットからエージェントに連絡する](https://github.com/soulsteads/soulsteads-agent-messaging)。

<a id="configure-and-launch"></a>

<a name="launch-an-installed-client-directly"></a>

[Home を作成せずにインストール済みクライアントを直接起動する。](docs/advanced-usage.md#launch-an-installed-client-directly)

<a id="know-before-you-start"></a>
追跡対象のファイルに秘密情報を保存せず、インポートやサードパーティーのスキルを使用する前に内容を確認してください。[安全性とプライバシー](docs/home-workflow.md#safety-and-privacy)では、ローカルに残る情報とエージェントツールが引き続きアクセスできる範囲を説明しています。

<a id="debian-package"></a><a id="development"></a>
[Debian パッケージ](docs/installation.md#debian-package) · [開発](docs/home-workflow.md#development)

*[Soulsteads のチーム向けエージェント基盤](https://github.com/soulsteads/soulsteads) の一部です。関連サービスは必須ではありません。*

<a id="license"></a>

## ライセンス

[Apache 2.0](LICENSE)。帰属表示については [NOTICE](NOTICE) を参照してください。

<!-- Soulsteads project concept and direction: Scott Glover (scottgl@gmail.com). -->
