"""JSON Pointer (RFC 6901): addressing, escaping, and the decode-order trap.

    python3 pointer.py > output-pointer.txt
"""
from jsonpointer import JsonPointer, JsonPointerException, resolve_pointer

from edits import build


def naive_unescape(token: str) -> str:
    """The tempting order, which RFC 6901 section 4 rules out."""
    return token.replace("~0", "~").replace("~1", "/")


def rfc_unescape(token: str) -> str:
    """~1 first, then ~0, so '~01' stays '~1' instead of becoming '/'."""
    return token.replace("~1", "/").replace("~0", "~")


def main() -> None:
    record = build(1)[0]
    # A units table keyed by unit symbols, the kind of key that holds a slash.
    record["units"] = {"m/s": "wind_gust_ms", "~raw": "samples"}

    print("Addressing the series' record")

    for path in ["", "/buoy_id", "/position/lat", "/sensors/1/status",
                 "/units/m~1s", "/units/~0raw"]:
        value = resolve_pointer(record, path)
        shown = "<the whole document>" if path == "" else repr(value)
        print(f"  {path or '\"\"':<22} -> {shown}")

    print("\nBuilding a pointer from keys escapes them")

    for parts in (["units", "m/s"], ["units", "~raw"], ["a~1b"]):
        print(f"  {parts!s:<20} -> {JsonPointer.from_parts(parts).path}")

    print("\nDecoding the token '~01'")
    print(f"  naive order (~0 first): {naive_unescape('~01')!r}")
    print(f"  RFC order   (~1 first): {rfc_unescape('~01')!r}")

    print("\nArray indices are strict")

    for path in ["/sensors/2", "/sensors/3", "/sensors/01", "/sensors/-1",
                 "/sensors/-"]:
        try:
            value = resolve_pointer(record, path)
            print(f"  {path:<14} -> {value!r}")
        except JsonPointerException as error:
            print(f"  {path:<14} -> JsonPointerException: {error}")


if __name__ == "__main__":
    main()
