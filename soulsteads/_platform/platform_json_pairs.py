"""Pure duplicate-key checking for Python's JSON object_pairs_hook.

Use only with already bounded JSON input and the product's existing decoder.
This helper neither decodes input nor selects a numeric, schema, depth,
encoding, credential, authorization or error-disclosure policy.
"""


def _duplicate_error(_key):
    return ValueError("duplicate JSON object key")


def unique_object_pairs(pairs, *, duplicate_error=_duplicate_error):
    """Return the insertion-ordered dict or reject the first repeated key.

    json.loads calls this for each object (not arrays or scalars) and
    provides a list of decoded string keys and values. The optional
    product-owned exception factory receives the decoded duplicate key;
    default diagnostics never echo it. A caller replacing a legacy hook
    must preserve its existing exception type/message and external error
    handling. The factory is called only when a duplicate actually occurs.
    This is not a full strict JSON decoder.
    """
    result = {}
    for key, value in pairs:
        if key in result:
            raise duplicate_error(key)
        result[key] = value
    return result
