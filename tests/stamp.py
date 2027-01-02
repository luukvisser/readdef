"""Write the digest of the module files into each of them: python3 tests/stamp.py

Run it after a change in one: same_build refuses a file of another version, and test_stamp.py a digest that is stale.
"""

import hashlib
import pathlib
import re

SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
# The line of a file that holds the digest.
LINE = re.compile(rb'^(BUILD = |same_build\()"[0-9a-f]*"(\)?)(?=\r?$)', re.MULTILINE)


def modules(src=SRC):
    """The files that are stamped: every module but the one that only starts the others."""
    return sorted(p for p in src.glob("readdef_*.py") if p.name != "readdef_start.py")


def stamped(src=SRC):
    """path -> what the file holds with the digest of now."""
    texts = {path: path.read_bytes() for path in modules(src)}
    rest = (p.name.encode() + b"\0" + LINE.sub(b"", t.replace(b"\r\n", b"\n")) for p, t in texts.items())
    digest = b'"%s"' % hashlib.sha256(b"".join(rest)).hexdigest()[:16].encode()
    return {path: LINE.sub(lambda m: m[1] + digest + m[2], text) for path, text in texts.items()}


def main():
    for path, text in stamped().items():
        if path.read_bytes() != text:
            path.write_bytes(text)


if __name__ == "__main__":
    main()
