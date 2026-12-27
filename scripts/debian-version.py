"""Read the built wheel's canonical version and map it to a Debian package version."""
from email.parser import BytesParser
from pathlib import Path
import re
import runpy
import sys


# The build uses python -I; load only the pinned adjacent build helper.
debian_version = runpy.run_path(str(Path(__file__).resolve().parents[1] / "soulsteads" / "_platform" / "platform_debian_version.py"))["debian_version"]


def main() -> None:
    root, project = sys.argv[1:]
    metadata = list(Path(root).glob('*.dist-info/METADATA'))
    if len(metadata) != 1:
        raise SystemExit('expected exactly one wheel METADATA file')
    headers = BytesParser().parsebytes(metadata[0].read_bytes(), headersonly=True)
    names, versions = headers.get_all('Name', []), headers.get_all('Version', [])
    normalize = lambda name: re.sub(r'[-_.]+', '-', name).lower()
    if len(names) != 1 or normalize(names[0]) != normalize(project) or len(versions) != 1:
        raise SystemExit('unexpected wheel project name or version metadata')
    # The .dist-info directory is normalized by the wheel builder even when
    # its Version header preserves the original spelling (e.g. Hatchling).
    distribution, separator, canonical = metadata[0].parent.name.removesuffix('.dist-info').rpartition('-')
    if not separator or normalize(distribution) != normalize(project):
        raise SystemExit('unexpected wheel .dist-info directory')
    print(debian_version(canonical))


if __name__ == '__main__':
    main()
