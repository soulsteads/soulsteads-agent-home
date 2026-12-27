# Pinned Platform Python components

The `_platform` directory inside `soulsteads/` is a generated source bundle, not a second implementation. Keep the product's decoder, validation, exception messages, package metadata and installer policy local. The product and its installed wheel need no network connection or separate Platform installation for these helpers.

The independent `platform-components.pin.json` records the reviewed public Platform source commit, manifest digest and exporter commit. Do not update the pin from a changed bundle; review the new source and record the expected digest independently. The product includes Platform's Apache-2.0 notice.

To regenerate, start from a trusted local checkout of the public [Soulsteads Platform repository](https://github.com/soulsteads/soulsteads-platform) with the pinned source and exporter commits available. Use the exporter at `f9efef3e5ef0945962360a83533f7fa8f66d9d33`:

```bash
python3 -B tooling/component_bundle.py export \
  --source /path/to/soulsteads-platform \
  --commit d036642ebb17d26dd33fc299cff35f9639c768e2 \
  --component python-debian-version \
  --component python-json-pairs \
  --output /path/to/new-component-bundle
python3 -B tooling/component_bundle.py verify \
  --bundle /path/to/new-component-bundle \
  --commit d036642ebb17d26dd33fc299cff35f9639c768e2 \
  --manifest-sha256 9dae9da453d0c927b9790639d8c1b557dd4351065534d1ddfaebad06e0ff72f5
```

After verification, review the generated files and proposed independent pin update together. Copy only the exact bundle into the package; do not mix component versions or edit generated helpers. The existing package workflow verifies the source pin and the bytes carried in the actual wheel and source distribution, in addition to product-owned native and packaging tests:

```bash
python3 -B scripts/verify-platform-components.py
python3 -B scripts/verify-platform-components.py --wheel dist/your-package.whl --sdist dist/your-package.tar.gz
```
