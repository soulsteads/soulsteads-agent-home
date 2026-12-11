"""macOS Keychain adapter for Home's per-alias credential store."""

from contextlib import contextmanager

from .core import HomeError


@contextmanager
def collection():
    try:
        import Security
    except ImportError:
        raise HomeError("credential vault support requires installing soulsteads[vault]") from None
    try:
        status, keychain = Security.SecKeychainCopyDefault(None)
        _check(Security, status)
        status, flags = Security.SecKeychainGetStatus(keychain, None)
        _check(Security, status)
        if not flags & Security.kSecUnlockStateStatus:
            raise HomeError("unlock the default macOS Keychain before using the credential vault")
        status, interaction = Security.SecKeychainGetUserInteractionAllowed(None)
        _check(Security, status)
        _check(Security, Security.SecKeychainSetUserInteractionAllowed(False))
        try:
            yield _Collection(Security, keychain)
        finally:
            _check(Security, Security.SecKeychainSetUserInteractionAllowed(interaction))
    except HomeError:
        raise
    except Exception:
        # Native adapter diagnostics may contain query data.
        raise HomeError("credential vault unavailable; check access to the default macOS Keychain") from None


def _check(api, status):
    if status == api.errSecInteractionNotAllowed:
        raise HomeError("credential vault requires access to the unlocked default macOS Keychain")
    if status != api.errSecSuccess:
        raise HomeError("credential vault unavailable; check access to the default macOS Keychain")


class _Collection:
    def __init__(self, api, keychain):
        self.api = api
        self.keychain = keychain

    def _query(self, attributes):
        api = self.api
        query = {
            api.kSecClass: api.kSecClassGenericPassword,
            api.kSecAttrService: attributes["application"] + ":" + attributes["home"],
            api.kSecMatchSearchList: [self.keychain],
        }
        if "alias" in attributes:
            query[api.kSecAttrAccount] = attributes["alias"]
        return query

    def search_items(self, attributes):
        api = self.api
        query = self._query(attributes)
        status, rows = api.SecItemCopyMatching({
            **query,
            api.kSecReturnAttributes: True,
            api.kSecMatchLimit: api.kSecMatchLimitAll,
        }, None)
        if status == api.errSecItemNotFound:
            return []
        _check(api, status)
        items = []
        for row in rows:
            if row.get(api.kSecAttrService) != query[api.kSecAttrService]:
                raise HomeError("credential record belongs to a different Home")
            selected = {**attributes, "alias": row.get(api.kSecAttrAccount)}
            items.append(_Item(self, selected))
        return items

    def create_item(self, label, attributes, value, *, replace, content_type):
        from Foundation import NSData

        api = self.api
        query = self._query(attributes)
        del query[api.kSecMatchSearchList]
        status, _ = api.SecItemAdd({
            **query,
            api.kSecUseKeychain: self.keychain,
            api.kSecAttrLabel: label,
            api.kSecValueData: NSData.dataWithBytes_length_(value, len(value)),
        }, None)
        if status == api.errSecDuplicateItem and replace:
            _Item(self, attributes).set_secret(value, content_type=content_type)
        else:
            _check(api, status)


class _Item:
    def __init__(self, collection, attributes):
        self.collection = collection
        self.attributes = attributes

    def get_attributes(self):
        return self.attributes.copy()

    def get_secret(self):
        api = self.collection.api
        status, value = api.SecItemCopyMatching({
            **self.collection._query(self.attributes),
            api.kSecReturnData: True,
            api.kSecMatchLimit: api.kSecMatchLimitOne,
        }, None)
        _check(api, status)
        return bytes(value)

    def set_secret(self, value, *, content_type):
        from Foundation import NSData

        api = self.collection.api
        status = api.SecItemUpdate(
            self.collection._query(self.attributes),
            {api.kSecValueData: NSData.dataWithBytes_length_(value, len(value))},
        )
        _check(api, status)

    def delete(self):
        api = self.collection.api
        _check(api, api.SecItemDelete(self.collection._query(self.attributes)))
