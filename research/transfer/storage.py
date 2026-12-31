"""Canonical UTF-8 payloads. Checksums cover uncompressed canonical data too."""
import gzip
import hashlib
import json
from pathlib import Path


def encode(obj):
    return json.dumps(obj, ensure_ascii=False, allow_nan=False, sort_keys=True,
                      separators=(",", ":")).encode("utf-8")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def stamp(obj):
    return digest(encode(obj))


def write(path, obj):
    path = Path(path)
    data = encode(obj)
    if path.suffix == ".gz":
        with path.open("wb") as file, gzip.GzipFile(filename="", mode="wb", fileobj=file,
                                                     compresslevel=6, mtime=0) as stream:
            stream.write(data)
    else:
        path.write_bytes(data + b"\n")
    return digest(data)


def load(path):
    with (gzip.open if str(path).endswith(".gz") else open)(path, "rb") as file:
        return json.load(file)


def index(folder):
    result = {}
    for path in sorted(folder.iterdir()):
        if path.name != "manifest.json" and path.is_file():
            data = path.read_bytes()
            info = dict(bytes=len(data), sha256=digest(data))
            if path.suffix == ".gz":
                raw = gzip.decompress(data)
                info.update(canonical=digest(raw), unpacked=len(raw))
            result[path.name] = info
    return result
