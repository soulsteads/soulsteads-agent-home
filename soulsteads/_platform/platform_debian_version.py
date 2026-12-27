"""Canonical wheel version to Debian version ordering used by Soulsteads.

Pure mapping extracted unchanged from Agent Home and Agent Skillstore.
The caller must supply a canonical wheel version and validate wheel identity.
No wheel reading, package building, installation or publishing occurs here.
"""
import re


def debian_version(version: str) -> str:
    # The wheel backend already normalized the PEP 440 spelling. Do not assign
    # Debian ordering to local version labels, which have different sort rules.
    match = re.fullmatch(
        r'(?:(?P<epoch>[1-9][0-9]*)!)?(?P<release>[0-9]+(?:\.[0-9]+)*)'
        r'(?:(?P<pre>a|b|rc)(?P<pre_number>[0-9]+))?'
        r'(?:\.post(?P<post>[0-9]+))?(?:\.dev(?P<dev>[0-9]+))?',
        version,
    )
    if match is None:
        raise SystemExit('unsupported wheel version for Debian packaging (local labels are not supported)')
    # PEP 440 treats trailing zero release components as equal. Preserve the
    # project's existing major.minor.patch stable output and pad shorter forms.
    release = match['release'].split('.')
    while len(release) > 3 and release[-1] == '0':
        release.pop()
    upstream = '.'.join(release + ['0'] * (3 - len(release)))
    if match['pre']:
        upstream += '~' + match['pre'] + match['pre_number']
    if match['post'] is not None:
        upstream += '+post' + match['post']
    if match['dev'] is not None:
        # A standalone dev release precedes even alpha. A dev release attached
        # to a pre/post release sorts immediately before that parent.
        upstream += ('~' if match['pre'] or match['post'] is not None else '~~') + 'dev' + match['dev']
    return (match['epoch'] + ':' if match['epoch'] else '') + upstream
