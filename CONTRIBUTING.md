# Contributing to Agent Home

You’re welcome here. You don’t need to know the whole codebase or write code to help: a clear bug report, a tested example, or a documentation correction is enough.

## A good first contribution

Try making a fresh Home or switching between two supported tools. Clearer instructions, a corrected starter file, or a small test for behavior that surprised you are good first contributions.

Start with [how a Home works](docs/home-workflow.md). Use a throwaway Home to test imports or settings changes; never share your own profile files.

If you’re not sure where to start, open an [issue](https://github.com/soulsteads/soulsteads-agent-home/issues) with what you tried and what you’d like to change. For a small, obvious fix, it’s fine to open a pull request directly. For a larger design or behavior change, start a discussion in an issue before investing a lot of time.

## Send a pull request

1. Fork the repository and create a branch from `main`.
2. Keep the change focused. Include a test or docs update where it will help the next person.
3. Open a PR against `main`. Say what changed, why, and what you verified. Link the issue if there is one. A draft PR is fine, especially if you want feedback early.

Name the runtime and version you tested. For an import fix, explain which sample files came over and which should stay with the original tool.

For a bug report, include the version or commit, the steps to reproduce, and what you expected instead. Use disposable data. Don’t post access tokens, private logs, or security-sensitive reproductions in a public issue; ask a maintainer how to share them privately.

## Check your change locally

Run `./validate.sh` before requesting review. Include the results and any
skipped checks in your PR. GitHub runs a short Linux check on pull requests.
Dispatch full platform and packaging workflows for release candidates.

Build from the repository root with Python 3.11+ and [uv](https://docs.astral.sh/uv/):

```sh
./build.sh
./build.sh --install-dir ./local-bin
```

The first command creates a wheel and source distribution in `dist/`; it reuses uv's dependency cache but rebuilds the package artifacts. The second additionally creates an isolated Python environment and the `soulsteads` launcher directly under `local-bin/`. A repeat from the same wheel and unchanged launcher is a no-op installation; a different existing installation is refused. Neither command creates an Agent Home, starts a service, changes global Python packages, or installs by default. `--help` lists the options. Use `PYTHON` to select an existing compatible interpreter; `UV_CACHE_DIR` can point to a persistent build cache.

Use Python 3.11 or later in a virtual environment. From the repository root, run:

```sh
python -m pip install '.[hermes,settings]'
python -m unittest discover -s tests -v
```

You don’t need to run the whole CI matrix for a first PR. If you couldn’t run a relevant check, just say which one and why. See the [CI workflow](.github/workflows/test.yml) for the full setup. Contributions follow the repository’s [license](LICENSE).
