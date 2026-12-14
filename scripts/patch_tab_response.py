#!/usr/bin/env python3
"""Patch protobuf assets: replace snaptubeapp.com with Worker domain.

Uses blackboxprotobuf for schema-less decode/encode, preserving protobuf
semantics and updating all length prefixes correctly.
"""
import json
import sys
from pathlib import Path

try:
    import blackboxprotobuf
except ImportError:
    print("ERROR: blackboxprotobuf not installed. Run: pip install blackboxprotobuf", file=sys.stderr)
    sys.exit(1)

OLD = "snaptubeapp.com"
NEW = "snapdragon.bbtt77290.workers.dev"

FILES = [
    "group2_tab_response_search",
    "fbvideodown_tab_response_search",
    "in_tab_response_search",
    "sssgram_tab_response_search",
    "ssstik_tab_response_search",
    "group1_tab_response_search",
]


def replace_recursive(obj):
    """Recursively replace OLD with NEW in all strings."""
    if isinstance(obj, str):
        return obj.replace(OLD, NEW)
    if isinstance(obj, bytes):
        return obj
    if isinstance(obj, dict):
        return {k: replace_recursive(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [replace_recursive(v) for v in obj]
    return obj


def count_occurrences(obj, needle):
    if isinstance(obj, str):
        return obj.count(needle)
    if isinstance(obj, bytes):
        return obj.count(needle.encode() if isinstance(needle, str) else needle)
    if isinstance(obj, dict):
        return sum(count_occurrences(v, needle) for v in obj.values())
    if isinstance(obj, list):
        return sum(count_occurrences(v, needle) for v in obj)
    return 0


def debug_dump(obj, depth=0, max_depth=3):
    """Print structure of decoded protobuf for diagnostics."""
    indent = "  " * depth
    if isinstance(obj, dict):
        for k, v in obj.items():
            print(f"{indent}field {k}: {type(v).__name__}")
            if depth < max_depth:
                debug_dump(v, depth + 1, max_depth)
            elif isinstance(v, (str, bytes)):
                preview = v[:60] if isinstance(v, str) else v[:60]
                print(f"{indent}  = {preview!r}")
    elif isinstance(obj, list):
        for i, v in enumerate(obj[:3]):
            print(f"{indent}[{i}]: {type(v).__name__}")
            if depth < max_depth:
                debug_dump(v, depth + 1, max_depth)
    elif isinstance(obj, (str, bytes)):
        print(f"{indent}= {obj[:80]!r}")


def patch_file(path: Path) -> tuple:
    original = path.read_bytes()
    if OLD.encode() not in original:
        print(f"DEBUG {path.name}: OLD not in raw bytes (size={len(original)})")
        return 0, 0

    message, typedef = blackboxprotobuf.decode_message(original)
    print(f"DEBUG {path.name}: decoded OK")
    debug_dump(message, max_depth=3)
    occurrences_before = count_occurrences(message, OLD)
    print(f"DEBUG {path.name}: count_occurrences(OLD) = {occurrences_before}")
    # also try bytes
    occurrences_bytes = count_occurrences(message, OLD.encode())
    print(f"DEBUG {path.name}: count_occurrences(OLD as bytes) = {occurrences_bytes}")
    try:
        print(f"DEBUG {path.name}: JSON = {json.dumps(message, default=str)[:500]}")
    except Exception as e:
        print(f"DEBUG {path.name}: JSON dump failed: {e}")
    if occurrences_before == 0 and occurrences_bytes == 0:
        return 0, 0

    message = replace_recursive(message)
    encoded = blackboxprotobuf.encode_message(message, typedef)

    occurrences_after = encoded.count(OLD.encode())
    if occurrences_after != 0:
        raise SystemExit(f"{path.name}: {occurrences_after} occurrences of {OLD} remain after patch")

    expected_new = occurrences_before
    actual_new = encoded.count(NEW.encode())
    if actual_new != expected_new:
        raise SystemExit(
            f"{path.name}: expected {expected_new} new domain occurrences, found {actual_new}"
        )

    path.write_bytes(encoded)
    return occurrences_before, len(encoded) - len(original)


def main():
    if len(sys.argv) != 2:
        raise SystemExit("Usage: patch_tab_response.py <apk_work/assets>")
    assets_dir = Path(sys.argv[1])
    if not assets_dir.is_dir():
        raise SystemExit(f"Assets directory not found: {assets_dir}")

    total_replacements = 0
    for name in FILES:
        path = assets_dir / name
        if not path.is_file():
            print(f"MISSING {name}, skipping")
            continue
        before, size_delta = patch_file(path)
        if before > 0:
            print(f"PATCHED {name}: {before} occurrences, {size_delta:+d} bytes")
            total_replacements += before
        else:
            print(f"SKIPPED {name}: no occurrences of {OLD}")

    print(f"Total replacements: {total_replacements}")
    if total_replacements == 0:
        raise SystemExit("No replacements made; expected at least one")


if __name__ == "__main__":
    main()
