"""Qualify the installed vault against a synthetic Keychain on a disposable Mac."""

from collections import Counter
from contextlib import ExitStack, contextmanager
from functools import partial
import os
from pathlib import Path
import secrets
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch


def require_hosted_mac():
    if (
        sys.platform != "darwin"
        or os.environ.get("GITHUB_ACTIONS") != "true"
        or os.environ.get("RUNNER_ENVIRONMENT") != "github-hosted"
        or os.environ.get("RUNNER_OS") != "macOS"
    ):
        raise SystemExit("Keychain qualification requires a GitHub-hosted macOS runner")
    root = os.environ.get("RUNNER_TEMP")
    if not root or not Path(root).is_absolute() or not Path(root).is_dir():
        raise SystemExit("Keychain qualification requires an existing absolute RUNNER_TEMP")
    return Path(root).resolve(strict=True)


def status(api, operation, result):
    if result != api.errSecSuccess:
        raise AssertionError(f"{operation} failed with OSStatus {result}")


def value(api, operation, result):
    code, data = result
    status(api, operation, code)
    return data


def keychain_path(api, keychain):
    result, _, raw = api.SecKeychainGetPath(keychain, 4096, None)
    status(api, "read Keychain reference path", result)
    return Path(os.fsdecode(bytes(raw).split(b"\0", 1)[0])).resolve()


def default_keychain(api):
    result, keychain = api.SecKeychainCopyDefault(None)
    if result == api.errSecNoDefaultKeychain:
        return None
    status(api, "copy default Keychain reference", result)
    return keychain


def domain_search_list(api, domain):
    references = value(api, "copy Keychain domain search list", api.SecKeychainCopyDomainSearchList(domain, None))
    return tuple(references)


def effective_search_paths(api):
    references = value(api, "copy effective Keychain search list", api.SecKeychainCopySearchList(None))
    return tuple(keychain_path(api, item) for item in references)


def interaction_allowed(api):
    return bool(value(api, "read Keychain interaction policy", api.SecKeychainGetUserInteractionAllowed(None)))


def set_interaction(api, allowed):
    status(api, "set Keychain interaction policy", api.SecKeychainSetUserInteractionAllowed(allowed))


def require_fixture_selected(api, path):
    default = default_keychain(api)
    if default is None or keychain_path(api, default) != path:
        raise AssertionError("the synthetic fixture is not the current default")
    user_list = domain_search_list(api, api.kSecPreferencesDomainUser)
    if tuple(keychain_path(api, item) for item in user_list) != (path,):
        raise AssertionError("the synthetic fixture is not the exact user Keychain search list")
    # Security merges read-only ambient domains into its effective list.
    inherited = tuple(
        keychain_path(api, item)
        for domain in (api.kSecPreferencesDomainDynamic, api.kSecPreferencesDomainCommon)
        for item in domain_search_list(api, domain)
    )
    if path in inherited or Counter(effective_search_paths(api)) != Counter((*inherited, path)):
        raise AssertionError("effective Keychain search list contains unexpected references")
    return len(inherited)


@contextmanager
def fixture_item_operations(api, path):
    calls = Counter()

    def scoped(operation, native, query, *args):
        if operation == "SecItemAdd":
            add_target = query.get(api.kSecUseKeychain)
            targets = () if add_target is None else (add_target,)
            other_target = api.kSecMatchSearchList in query
        else:
            targets = query.get(api.kSecMatchSearchList, ())
            other_target = api.kSecUseKeychain in query
        if (
            other_target
            or query.get(api.kSecUseDataProtectionKeychain)
            or tuple(keychain_path(api, item) for item in targets) != (path,)
        ):
            raise AssertionError(f"{operation} must target only the disposable Keychain")
        calls[operation] += 1
        return native(query, *args)

    with ExitStack() as stack:
        for operation in ("SecItemAdd", "SecItemCopyMatching", "SecItemUpdate", "SecItemDelete"):
            guard = partial(scoped, operation, getattr(api, operation))
            stack.enter_context(patch.object(api, operation, guard))
        yield calls


def run_worker(temp, mode, path):
    env = {
        key: os.environ[key]
        for key in ("HOME", "PATH", "GITHUB_ACTIONS", "RUNNER_ENVIRONMENT", "RUNNER_OS", "RUNNER_TEMP")
        if key in os.environ
    }
    env.update(
        TMPDIR=str(temp),
        XDG_CONFIG_HOME=str(temp / "config"),
        XDG_CACHE_HOME=str(temp / "cache"),
        GIT_CONFIG_GLOBAL=os.devnull,
        GIT_CONFIG_NOSYSTEM="1",
        GIT_AUTHOR_NAME="Keychain fixture",
        GIT_AUTHOR_EMAIL="keychain@example.invalid",
        GIT_COMMITTER_NAME="Keychain fixture",
        GIT_COMMITTER_EMAIL="keychain@example.invalid",
    )
    subprocess.run(
        [sys.executable, "-IB", __file__, mode, str(path)],
        cwd=temp, env=env, stdin=subprocess.DEVNULL, timeout=25, check=True,
    )


def worker(api, mode, path):
    from soulsteads import core, keychain, vault

    assert Path(vault.__file__).resolve().is_relative_to(Path(sys.prefix).resolve())
    require_fixture_selected(api, path)
    first, second = path.parent / "home-one", path.parent / "home-two"
    alias = "fixture-credential"
    first_value = "synthetic café value\n"
    second_value = "a separate synthetic value"
    updated_value = "synthetic replacement"
    bindings = {"FIXTURE_VALUE": (alias, None)}

    if mode == "lock":
        starting_policy = interaction_allowed(api)
        try:
            vault.list_aliases(first)
        except core.HomeError as exc:
            assert str(exc) == "unlock the default macOS Keychain before using the credential vault"
        else:
            raise AssertionError("the locked fixture accepted a credential operation")
        assert interaction_allowed(api) == starting_policy
        print("PASS: locked synthetic Keychain refused access without prompting or changing policy")
        return

    if mode == "cleanup-check":
        assert vault.resolve_environment(first, bindings) == {"FIXTURE_VALUE": updated_value}
        assert vault.resolve_environment(second, bindings) == {"FIXTURE_VALUE": second_value}
        vault.delete_value(first, alias)
        assert vault.list_aliases(first) == []
        assert vault.resolve_environment(second, bindings) == {"FIXTURE_VALUE": second_value}
        vault.delete_value(second, alias)
        assert vault.list_aliases(second) == []
        print("PASS: unlock preserved both values; deletion was confined to each Home")
        return

    assert mode == "exercise"
    original_policy = interaction_allowed(api)
    try:
        # Verify the adapter turns prompts off while opened and restores the
        # caller's permission. No item operations take place in this probe.
        set_interaction(api, True)
        with keychain.collection():
            assert not interaction_allowed(api)
        assert interaction_allowed(api)
        set_interaction(api, False)
        core.create("first", "pi", path=first, with_skills=False)
        core.create("second", "pi", path=second, with_skills=False)
        assert vault.list_aliases(first) == vault.list_aliases(second) == []
        vault.set_value(first, alias, first_value.encode())
        assert vault.list_aliases(first) == [alias] and vault.list_aliases(second) == []
        assert vault.resolve_environment(first, bindings) == {"FIXTURE_VALUE": first_value}
        try:
            vault.resolve_environment(second, bindings)
        except core.HomeError as exc:
            assert str(exc) == f"credential alias not found: {alias}"
        else:
            raise AssertionError("a second Home received the first Home's record")
        vault.set_value(second, alias, second_value.encode())
        vault.set_value(first, alias, updated_value.encode())
        assert vault.resolve_environment(first, bindings) == {"FIXTURE_VALUE": updated_value}
        assert vault.resolve_environment(second, bindings) == {"FIXTURE_VALUE": second_value}
        assert not interaction_allowed(api)
        print("PASS: real create, list, read and replace with exact two-Home scope")
    finally:
        set_interaction(api, original_policy)


def controller(api, runner_temp):
    before_default = default_keychain(api)
    before_path = keychain_path(api, before_default) if before_default is not None else None
    domain = api.kSecPreferencesDomainUser
    before_search = domain_search_list(api, domain)
    before_paths = tuple(keychain_path(api, item) for item in before_search)
    before_effective = effective_search_paths(api)
    before_interaction = interaction_allowed(api)
    with TemporaryDirectory(prefix="soulsteads-keychain-", dir=runner_temp) as directory:
        temp = Path(directory).resolve()
        requested = temp / "fixture.keychain-db"
        fixture = None
        selected = None
        password = secrets.token_urlsafe(32).encode("ascii")
        try:
            set_interaction(api, False)
            fixture = value(
                api, "create synthetic Keychain",
                api.SecKeychainCreate(os.fsencode(requested), len(password), password, False, None, None),
            )
            selected = keychain_path(api, fixture)
            if selected.parent != temp or selected.name not in {"fixture.keychain", "fixture.keychain-db"}:
                raise AssertionError("Keychain creation did not return the disposable fixture")
            status(
                api, "select only synthetic Keychain in user search list",
                api.SecKeychainSetDomainSearchList(domain, [fixture]),
            )
            status(api, "set disposable default Keychain", api.SecKeychainSetDefault(fixture))
            inherited_count = require_fixture_selected(api, selected)
            print(
                f"PASS: exact disposable default and one user search entry. "
                f"{inherited_count} inherited effective entries accounted for",
                flush=True,
            )
            status(api, "unlock synthetic Keychain", api.SecKeychainUnlock(fixture, len(password), password, True))
            run_worker(temp, "exercise", selected)
            status(api, "lock only synthetic Keychain", api.SecKeychainLock(fixture))
            flags = value(api, "read fixture lock state", api.SecKeychainGetStatus(fixture, None))
            assert not flags & api.kSecUnlockStateStatus
            run_worker(temp, "lock", selected)
            status(api, "reopen synthetic Keychain", api.SecKeychainUnlock(fixture, len(password), password, True))
            run_worker(temp, "cleanup-check", selected)
        finally:
            cleanup = []

            def restore(operation, action):
                try:
                    status(api, operation, action())
                except Exception as exc:
                    cleanup.append(exc)

            if before_default is not None:
                restore("restore original default reference", lambda: api.SecKeychainSetDefault(before_default))
            if selected is not None and selected.parent == temp and selected.name in {"fixture.keychain", "fixture.keychain-db"}:
                # Removing the selected default also clears the setting if no
                # default existed originally. Setting a null default isn't
                # accepted by all supported Security versions.
                restore("delete only synthetic Keychain", lambda: api.SecKeychainDelete(fixture))
            restore(
                "restore original user search references",
                lambda: api.SecKeychainSetDomainSearchList(domain, before_search),
            )
            restore("restore initial interaction policy", lambda: api.SecKeychainSetUserInteractionAllowed(before_interaction))
            assert not cleanup, cleanup
            restored = default_keychain(api)
            assert (keychain_path(api, restored) if restored is not None else None) == before_path
            assert tuple(keychain_path(api, item) for item in domain_search_list(api, domain)) == before_paths
            assert effective_search_paths(api) == before_effective
            assert interaction_allowed(api) == before_interaction
            if selected is not None:
                assert not selected.exists()
            print(
                f"PASS: disposable Keychain removed and original runner preferences recovered "
                f"(default present={before_default is not None}, original user search entries={len(before_paths)}, "
                f"original effective entries={len(before_effective)})",
                flush=True,
            )


if __name__ == "__main__":
    runner_temp = require_hosted_mac()
    import Security

    if len(sys.argv) == 1:
        controller(Security, runner_temp)
    elif len(sys.argv) == 3 and sys.argv[1] in {"exercise", "lock", "cleanup-check"}:
        candidate = Path(sys.argv[2]).resolve(strict=True)
        if (
            candidate.parent.parent != runner_temp
            or not candidate.parent.name.startswith("soulsteads-keychain-")
            or candidate.name not in {"fixture.keychain", "fixture.keychain-db"}
        ):
            raise SystemExit("invalid disposable Keychain path")
        mode = sys.argv[1]
        with fixture_item_operations(Security, candidate) as calls:
            worker(Security, mode, candidate)
        expected = {
            "exercise": {"SecItemAdd", "SecItemCopyMatching", "SecItemUpdate"},
            "lock": set(),
            "cleanup-check": {"SecItemCopyMatching", "SecItemDelete"},
        }
        assert set(calls) == expected[mode], (mode, calls)
        print(f"PASS: {mode} issued {calls.total()} item operations, all scoped to the disposable Keychain", flush=True)
    else:
        raise SystemExit("invalid Keychain qualification arguments")
