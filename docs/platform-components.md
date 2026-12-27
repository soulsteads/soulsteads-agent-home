# Pinned Platform Python components

The `_platform` directory inside `soulsteads/` is a generated source bundle, not a second implementation. Keep the product's decoder, validation, exception messages, package metadata and installer policy local. The product and its installed wheel need no network connection or separate Platform installation for these helpers.

The independent `platform-components.pin.json` records the reviewed public Platform source commit, manifest digest and exporter commit. Do not update the pin from a changed bundle; review the new source and record the expected digest independently. The product includes Platform's Apache-2.0 notice.

The development checkout has a fixed public Git submodule at `platform/`. It
records the same source commit as the generated component manifest. The
submodule is never packaged or accessed by the installed CLI. Ordinary source
archives, wheels and Debian packaging use the verified committed snapshots
without Git or a separate Platform install.

## Verify a development checkout

From a fresh trusted product checkout, run:

```bash
bash scripts/verify-platform-checkout.sh
```

The script first checks the canonical Git submodule declaration and reviewed
gitlink before fetching the exact public commit over HTTPS without credentials.
It then verifies the committed generated bundle using the pinned Platform
consumer verifier, followed by the product's independent artifact verifier.
CI runs this before using the generated helpers. For an already initialized
checkout, use the offline verifier directly:

```bash
python3 -B platform/tooling/component_bundle.py verify-consumer \
  --consumer . \
  --bundle soulsteads/_platform \
  --commit ea2e08ec4a86508fa34d7a32b639c0ee8504b59a \
  --component python-debian-version \
  --component python-json-pairs \
  --manifest-sha256 02a2237176be3ff448779361d3e0e8d496f8dcd2c9f51531f675c4e702c05c04
python3 -I -B scripts/verify-platform-components.py
```

## Update reviewed components

Review the new Platform source revision independently; update the gitlink,
generated bundle, manifest pin and CI's reviewed literals together. Export
only the selected components from the reviewed commit in the local Platform
checkout to a new directory outside that checkout. The
[Platform component distribution guide](https://github.com/soulsteads/soulsteads-platform/blob/ea2e08ec4a86508fa34d7a32b639c0ee8504b59a/docs/component-distribution.md)
explains the export and verification commands. Never edit generated helper
files or silently update the pin to match changed bundle contents.

## Verify release artifacts without Git

After building a wheel and source distribution, verify the actual output
files with the product's independent source and archive check:

```bash
python3 -I -B scripts/verify-platform-components.py \
  --wheel dist/your-package.whl --sdist dist/your-package.tar.gz
```

This check refuses mismatched component bytes, the full Platform development
checkout and Git metadata in the package artifacts. The product package
workflow also runs product-owned installation and behavior tests.
