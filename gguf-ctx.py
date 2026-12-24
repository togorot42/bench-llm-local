#!/usr/bin/env python3
"""Reads the native training context (*.context_length) from the GGUF header.

Minimal parser: it only reads the metadata (not the tensors) and stops as soon
as the field is found. Avoids depending on numpy and gguf-py.
"""
import struct
import sys

# GGUF value types
U8, I8, U16, I16, U32, I32, F32, BOOL, STRING, ARRAY, U64, I64, F64 = range(13)
FIXED = {U8: 1, I8: 1, U16: 2, I16: 2, U32: 4, I32: 4, F32: 4, BOOL: 1, U64: 8, I64: 8, F64: 8}
FMT = {U8: "<B", I8: "<b", U16: "<H", I16: "<h", U32: "<I", I32: "<i",
       F32: "<f", BOOL: "<?", U64: "<Q", I64: "<q", F64: "<d"}


def read_val(fh, vtype):
    """Reads a value, skipping the content of the types we do not need."""
    if vtype in FIXED:
        return struct.unpack(FMT[vtype], fh.read(FIXED[vtype]))[0]
    if vtype == STRING:
        (n,) = struct.unpack("<Q", fh.read(8))
        return fh.read(n).decode("utf-8", "replace")
    if vtype == ARRAY:
        (etype,) = struct.unpack("<I", fh.read(4))
        (n,) = struct.unpack("<Q", fh.read(8))
        for _ in range(n):
            read_val(fh, etype)  # skipped: no array is needed here
        return None
    raise ValueError(f"unknown GGUF type: {vtype:d}")


def context_length(path):
    with open(path, "rb") as fh:
        if fh.read(4) != b"GGUF":
            return None
        struct.unpack("<I", fh.read(4))       # version
        struct.unpack("<Q", fh.read(8))       # tensor_count
        (kv_count,) = struct.unpack("<Q", fh.read(8))
        for _ in range(kv_count):
            (klen,) = struct.unpack("<Q", fh.read(8))
            key = fh.read(klen).decode("utf-8", "replace")
            (vtype,) = struct.unpack("<I", fh.read(4))
            val = read_val(fh, vtype)
            if key.endswith(".context_length"):
                return val
    return None


for path in sys.argv[1:]:
    name = path.rsplit("/", 1)[-1]
    try:
        print(f"{name:<46} {context_length(path)}")
    # Bench tool: any error on a file is printed, then the next one is read.
    except Exception as exc:  # noqa: BLE001
        print(f"{name:<46} ERROR {str(exc)[:50]}")
