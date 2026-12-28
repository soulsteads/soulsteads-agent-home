import hashlib
import os
import shutil
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


COLLECTOR = Path(__file__).resolve().parents[1] / "scripts/release-manifest.py"
DEB = "soulsteads-agent-home_0.4.0_all.deb"
WHEEL = "soulsteads-0.4.0-py3-none-any.whl"
SDIST = "soulsteads-0.4.0.tar.gz"


@unittest.skipUnless(COLLECTOR.is_file(), "requires release scripts from the source checkout")
class ReleaseManifestTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.inputs = self.root / "matrix"
        self.output = self.root / "publication"
        self.assets = {}
        for platform, runner in (
            ("linux-x86_64", "ubuntu-24.04"),
            ("linux-aarch64", "ubuntu-24.04-arm"),
            ("macos-arm64", "macos-15"),
            ("macos-x86_64", "macos-15-intel"),
        ):
            directory = self.inputs / f"agent-home-{runner}"
            directory.mkdir(parents=True)
            files = [f"soulsteads-agent-home-0.4.0-{platform}.tar.gz"]
            if platform.startswith("linux-"):
                files.append(DEB)
            if platform == "linux-x86_64":
                files.extend((WHEEL, SDIST))
            for name in files:
                path = directory / name
                data = f"{platform}/{name}".encode()
                path.write_bytes(data)
                if name != DEB or platform == "linux-x86_64":
                    self.assets[name] = data

    def collect(self):
        return subprocess.run(
            [sys.executable, "-IB", str(COLLECTOR), "0.4.0", str(self.inputs), str(self.output)],
            capture_output=True,
            text=True,
            timeout=10,
        )

    def test_bash_quickstart_uses_verified_dynamic_manifest(self):
        installer = COLLECTOR.parent.parent / "install.sh"
        if not installer.is_file():
            self.skipTest("requires Bash installer from source checkout")
        script = installer.read_text()
        verifier = installer.parent / "scripts/verify-install-fragments.sh"
        result = subprocess.run(["bash", str(verifier)], capture_output=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('endpoint="$base/releases/latest"', script)
        self.assertIn('asset="soulsteads-$version-py3-none-any.whl"', script)
        self.assertIn('verify_checksum_manifest "$work/SHA256SUMS"', script)
        self.assertIn('[[ ${actual%% *} == "$digest" ]]', script)
        self.assertIn('installed_version=$("$cli" --version)', script)
        self.assertIn('[[ $installed_version == "soulsteads $version" ]]', script)
        self.assertIn('[[ $mode == release && $tag == v0.3.0 ]]', script)

    def test_release_checksum_uses_either_available_utility(self):
        installer = COLLECTOR.parent.parent / "install.sh"
        if not installer.is_file():
            self.skipTest("requires Bash installer from source checkout")
        names = [WHEEL, SDIST, DEB, *(
            f"soulsteads-agent-home-0.4.0-{platform}.tar.gz"
            for platform in ("linux-aarch64", "linux-x86_64", "macos-arm64", "macos-x86_64")
        )]
        (self.root / WHEEL).write_bytes(b"deliberately mismatched synthetic wheel")
        (self.root / "SHA256SUMS").write_text("".join(f"{'0' * 64}  {name}\n" for name in names))
        for utility in ("sha256sum", "shasum"):
            if not shutil.which(utility):
                continue
            with self.subTest(utility=utility):
                bin_dir = self.root / utility
                bin_dir.mkdir()
                for cmd in ("git", "wc", "tr", "mktemp", "rm", "cp", utility):
                    (bin_dir / cmd).symlink_to(shutil.which(cmd))
                (bin_dir / "python3").symlink_to(sys.executable)
                if utility == "shasum" and shutil.which("perl"):
                    (bin_dir / "perl").symlink_to(shutil.which("perl"))
                # Download only synthetic fixture bytes. A checksum failure
                # must occur before uv can touch an installation directory.
                curl = bin_dir / "curl"
                curl.write_text(r'''#!/bin/bash
set -eu
head=0
output=
url=
while [[ $# -gt 0 ]]; do
  case "$1" in
    --head) head=1 ;;
    --output) shift; output=$1 ;;
    https://*) url=$1 ;;
  esac
  shift
done
base=https://github.com/soulsteads/soulsteads-agent-home
if [[ $head == 1 ]]; then
  [[ $url == "$base/releases/latest" ]]
  printf '200\t%s/releases/tag/v0.4.0' "$base"
else
  [[ $url == "$base/releases/download/v0.4.0/"* && -n $output ]]
  cp "$FIXTURE/${url##*/}" "$output"
  printf '200\t%s' "$url"
fi
''')
                curl.chmod(0o700)
                uv = bin_dir / "uv"
                uv.write_text("#!/bin/bash\nexit 99\n")
                uv.chmod(0o700)
                home = self.root / f"home-{utility}"
                home.mkdir(mode=0o700)
                env = dict(os.environ, PATH=str(bin_dir), HOME=str(home), TMPDIR=str(self.root),
                           FIXTURE=str(self.root), XDG_DATA_HOME=str(home / "data"),
                           XDG_BIN_HOME=str(home / "bin"), SOULSTEADS_BIN_DIR=str(home / "bin"))
                result = subprocess.run(["/bin/bash", "-s"], input=installer.read_bytes(),
                                        env=env, capture_output=True, timeout=10)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(b"Release wheel checksum mismatch", result.stderr)
                self.assertFalse((home / "data").exists())
                self.assertFalse((home / "bin").exists())

    def test_exact_output_and_manifest(self):
        result = self.collect()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual({entry.name for entry in self.output.iterdir()}, {*self.assets, "SHA256SUMS"})
        for name, data in self.assets.items():
            self.assertEqual((self.output / name).read_bytes(), data)
        self.assertEqual(
            (self.output / "SHA256SUMS").read_text(),
            "".join(f"{hashlib.sha256(data).hexdigest()}  {name}\n" for name, data in sorted(self.assets.items())),
        )

    def test_rejects_unexpected_duplicate_asset(self):
        (self.inputs / "agent-home-macos-15" / WHEEL).write_bytes(b"duplicate")
        self.assertNotEqual(self.collect().returncode, 0)
        self.assertFalse(self.output.exists())

    def test_rejects_missing_linux_arm_debian_evidence(self):
        (self.inputs / "agent-home-ubuntu-24.04-arm" / DEB).unlink()
        self.assertNotEqual(self.collect().returncode, 0)
        self.assertFalse(self.output.exists())

    def test_rejects_symlink_asset(self):
        path = self.inputs / "agent-home-ubuntu-24.04" / WHEEL
        path.unlink()
        path.symlink_to(self.inputs / "agent-home-ubuntu-24.04" / SDIST)
        self.assertNotEqual(self.collect().returncode, 0)
        self.assertFalse(self.output.exists())

    def test_refuses_to_replace_existing_output(self):
        self.output.mkdir()
        existing = self.output / WHEEL
        existing.write_bytes(b"existing release bytes")
        self.assertNotEqual(self.collect().returncode, 0)
        self.assertEqual(existing.read_bytes(), b"existing release bytes")
        self.assertFalse((self.output / "SHA256SUMS").exists())


if __name__ == "__main__":
    unittest.main()
