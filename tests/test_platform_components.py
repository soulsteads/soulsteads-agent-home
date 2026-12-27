"""Product-local acceptance checks for generated Platform source and archive integrity."""
import io
from pathlib import Path
import runpy
import shutil
import tarfile
import tempfile
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[1]
VERIFY = runpy.run_path(str(ROOT / "scripts/verify-platform-components.py"))
PACKAGE = VERIFY["SOURCE_PACKAGE"]
WHEEL_PACKAGE = VERIFY["WHEEL_PACKAGE"]


class PlatformComponentsTests(unittest.TestCase):
    def test_exact_source_and_tamper_refusal(self):
        expected, pin = VERIFY["verify_source"](ROOT)
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / PACKAGE).mkdir(parents=True)
            shutil.copytree(ROOT / PACKAGE / "_platform", root / PACKAGE / "_platform", ignore=shutil.ignore_patterns("__pycache__"))
            (root / "platform-components.pin.json").write_bytes(pin)
            self.assertEqual(VERIFY["verify_source"](root)[0], expected)
            component = root / PACKAGE / "_platform/platform_json_pairs.py"
            component.write_bytes(expected[component.name] + b"# changed\n")
            with self.assertRaises(ValueError):
                VERIFY["verify_source"](root)
            component.write_bytes(expected[component.name])
            manifest = root / PACKAGE / "_platform/components.json"
            manifest.write_bytes(expected[manifest.name] + b" ")
            with self.assertRaises(ValueError):
                VERIFY["verify_source"](root)
            manifest.write_bytes(expected[manifest.name])
            component.unlink()
            component.symlink_to(ROOT / PACKAGE / "_platform" / component.name)
            with self.assertRaises(OSError):
                VERIFY["verify_source"](root)

    def test_archive_tamper_refusal(self):
        expected, pin = VERIFY["verify_source"](ROOT)
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            wheel = root / "test.whl"
            sdist = root / "test.tar.gz"
            extras = {"submodule": "platform/LICENSE", "gitmodules": ".gitmodules", "git-metadata": ".git/config"}
            for bad in (None, "tamper", *extras):
                with zipfile.ZipFile(wheel, "w") as archive:
                    for name, content in expected.items():
                        archive.writestr(f"{WHEEL_PACKAGE}/_platform/{name}", content + (b"x" if bad == "tamper" and name == "platform_json_pairs.py" else b""))
                    if bad in extras:
                        archive.writestr(extras[bad], b"unexpected")
                with tarfile.open(sdist, "w:gz") as archive:
                    files = {f"{PACKAGE}/_platform/{name}": content for name, content in expected.items()}
                    files["platform-components.pin.json"] = pin
                    if bad in extras:
                        files[extras[bad]] = b"unexpected"
                    for name, content in files.items():
                        if bad == "tamper" and name.endswith("platform_json_pairs.py"):
                            content += b"x"
                        info = tarfile.TarInfo(f"fixture/{name}")
                        info.size = len(content)
                        archive.addfile(info, io.BytesIO(content))
                if bad:
                    with self.assertRaises(ValueError):
                        VERIFY["verify_wheel"](wheel, expected)
                    with self.assertRaises(ValueError):
                        VERIFY["verify_sdist"](sdist, expected, pin)
                else:
                    VERIFY["verify_wheel"](wheel, expected)
                    VERIFY["verify_sdist"](sdist, expected, pin)


if __name__ == "__main__":
    unittest.main()
