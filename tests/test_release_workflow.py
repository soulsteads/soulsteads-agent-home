import hashlib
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
