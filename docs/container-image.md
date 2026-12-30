# Run Agent Home in a container

From the repository root, build the Linux image with Docker or Podman and
check it using disposable, network-isolated state.

```sh
engine=docker  # or podman
image=localhost/soulsteads-agent-home:local
"$engine" build -t "$image" .
sh scripts/smoke-container.sh "$engine" "$image"
volume=soulsteads-agent-home-data
"$engine" volume create "$volume"
```

The default command displays help. The image runs as UID/GID 10001 and
uses a private home under `/data`. Use a dedicated local volume. Avoid host
home directories, credentials in build contexts and engine sockets.

## Create a Home

```sh
"$engine" run --rm --network none -v "$volume:/data" "$image" \
  --agents-dir /data/agents create helper --runtime opencode
"$engine" run --rm --network none -v "$volume:/data" "$image" \
  --agents-dir /data/agents verify helper --format text
```

The second command should report that offline Home checks passed and
identify OpenCode as the selected runtime. Preserve the complete volume,
including local Git history, when upgrading or moving it. Back up the
volume privately while no writers are running.

The image includes Git, Python, PyYAML and tomlkit. Creating a Home does
not install a coding agent or give it permission to run. Launching a runtime
requires its executable, approved settings and provider access in the same
environment. See [Home workflow](home-workflow.md) for editing and tracking.
