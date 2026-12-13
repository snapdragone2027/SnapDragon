#!/usr/bin/env python3
"""Crash-recoverable Protobuf wire-format domain rewriter (v13)."""
from __future__ import annotations
import fcntl, hashlib, json, os, re, stat, sys, tempfile, uuid
from pathlib import Path

OLD_DOMAIN = b"snaptubeapp.com"
NEW_DOMAIN = b"snapdragon.bbtt77290.workers.dev"
TARGET_FILES = (
    "group1_tab_response_search", "group2_tab_response_search",
    "fbvideodown_tab_response_search", "in_tab_response_search",
    "sssgram_tab_response_search", "ssstik_tab_response_search",
)
MAX_GROUP_DEPTH = 32
JOURNAL_FILENAME = ".patch_journal.json"
LOCK_FILENAME = ".patch_transaction.lock"
HEX64 = re.compile(r"^[0-9a-f]{64}$")


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def file_sha(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def encode_varint(value: int) -> bytes:
    if not isinstance(value, int) or not 0 <= value <= 0xFFFFFFFFFFFFFFFF:
        raise ValueError("varint value outside uint64")
    out = bytearray()
    while value > 0x7f:
        out.append((value & 0x7f) | 0x80)
        value >>= 7
    out.append(value)
    return bytes(out)


def parse_varint(data: bytes, pos: int, end: int):
    if not (0 <= pos < end <= len(data)):
        raise ValueError("truncated varint")
    value = 0
    for i in range(10):
        p = pos + i
        if p >= end:
            raise ValueError("truncated varint")
        b = data[p]
        if i == 9 and (b & 0xfe):
            raise ValueError("varint overflow")
        value |= (b & 0x7f) << (7 * i)
        if not (b & 0x80):
            return value, p + 1
    raise ValueError("varint longer than 10 bytes")


def _tag(data: bytes, pos: int, end: int):
    tag, nxt = parse_varint(data, pos, end)
    field, wire = tag >> 3, tag & 7
    if not 1 <= field <= 536870911:
        raise ValueError(f"invalid field number {field} at {pos}")
    if wire in (6, 7):
        raise ValueError(f"reserved wire type {wire} at {pos}")
    return field, wire, nxt


def parse_message(data: bytes, pos: int = 0, end: int | None = None, depth: int = 0):
    if end is None:
        end = len(data)
    if not (0 <= pos <= end <= len(data)):
        raise ValueError("invalid message bounds")
    if depth > MAX_GROUP_DEPTH:
        raise ValueError("group nesting too deep")
    nodes, cur = [], pos
    while cur < end:
        start = cur
        field, wire, after = _tag(data, cur, end)
        if wire == 4:
            raise ValueError(f"unexpected END_GROUP at {start}")
        if wire == 0:
            _, cur = parse_varint(data, after, end)
            nodes.append(("raw", start, cur))
        elif wire == 1:
            cur = after + 8
            if cur > end: raise ValueError(f"truncated fixed64 at {start}")
            nodes.append(("raw", start, cur))
        elif wire == 2:
            length, payload = parse_varint(data, after, end)
            cur = payload + length
            if cur > end: raise ValueError(f"truncated length-delimited field at {start}")
            nodes.append(("bytes", start, after, payload, cur))
        elif wire == 3:
            if depth >= MAX_GROUP_DEPTH: raise ValueError("group nesting too deep")
            children, end_tag, cur = _parse_group(data, after, end, field, depth + 1)
            nodes.append(("group", start, after, end_tag, cur, children))
        elif wire == 5:
            cur = after + 4
            if cur > end: raise ValueError(f"truncated fixed32 at {start}")
            nodes.append(("raw", start, cur))
    return nodes


def _parse_group(data: bytes, pos: int, end: int, expected: int, depth: int):
    if depth > MAX_GROUP_DEPTH: raise ValueError("group nesting too deep")
    nodes, cur = [], pos
    while cur < end:
        start = cur
        field, wire, after = _tag(data, cur, end)
        if wire == 4:
            if field != expected:
                raise ValueError(f"group mismatch: expected {expected}, got {field}")
            return nodes, start, after
        if wire == 3:
            if depth >= MAX_GROUP_DEPTH: raise ValueError("group nesting too deep")
            children, end_tag, cur = _parse_group(data, after, end, field, depth + 1)
            nodes.append(("group", start, after, end_tag, cur, children))
        elif wire == 0:
            _, cur = parse_varint(data, after, end); nodes.append(("raw", start, cur))
        elif wire == 1:
            cur = after + 8
            if cur > end: raise ValueError("truncated fixed64 inside group")
            nodes.append(("raw", start, cur))
        elif wire == 2:
            length, payload = parse_varint(data, after, end); cur = payload + length
            if cur > end: raise ValueError("truncated length-delimited inside group")
            nodes.append(("bytes", start, after, payload, cur))
        elif wire == 5:
            cur = after + 4
            if cur > end: raise ValueError("truncated fixed32 inside group")
            nodes.append(("raw", start, cur))
        else:
            raise ValueError(f"invalid wire type {wire}")
    raise ValueError(f"unclosed group {expected}")


def _rewrite_nodes(data: bytes, nodes):
    out, count = [], 0
    for node in nodes:
        if node[0] == "raw":
            out.append(data[node[1]:node[2]])
        elif node[0] == "bytes":
            _, start, after, payload, finish = node
            value = data[payload:finish]
            if value == OLD_DOMAIN:
                out.append(data[start:after] + encode_varint(len(NEW_DOMAIN)) + NEW_DOMAIN)
                count += 1
            else:
                out.append(data[start:finish])
        else:
            _, start, after, end_tag, finish, children = node
            inner, n = _rewrite_nodes(data, children)
            out.append(data[start:after] + b"".join(inner) + data[end_tag:finish])
            count += n
    return out, count



def _field_wire(data: bytes, node):
    tag, _ = parse_varint(data, node[1], node[2])
    return tag >> 3, tag & 7


def _encode_length_field(data: bytes, node, payload: bytes) -> bytes:
    return data[node[1]:node[2]] + encode_varint(len(payload)) + payload


def _rewrite_tab_entry(payload: bytes):
    """Rewrite only TabItem field 2 (the URI string), preserving all other wire bytes."""
    nodes = parse_message(payload)
    out, labels, urls, replaced = [], 0, 0, 0
    for node in nodes:
        if node[0] != "bytes":
            finish = node[4] if node[0] == "group" else node[2]
            out.append(payload[node[1]:finish])
            continue
        field, wire = _field_wire(payload, node)
        value = payload[node[3]:node[4]]
        if field == 1 and wire == 2:
            labels += 1
            out.append(payload[node[1]:node[4]])
        elif field == 2 and wire == 2:
            urls += 1
            try:
                value.decode("utf-8")
            except UnicodeDecodeError as exc:
                raise ValueError("TabItem URI is not UTF-8") from exc
            expected = b"intent://" + OLD_DOMAIN + b"/"
            if not value.startswith(expected) or value.count(OLD_DOMAIN) != 1:
                raise ValueError("TabItem URI does not match the expected SnapTube intent host")
            rewritten_value = value.replace(OLD_DOMAIN, NEW_DOMAIN, 1)
            out.append(_encode_length_field(payload, node, rewritten_value))
            replaced += 1
        else:
            out.append(payload[node[1]:node[4]])
    if labels != 1 or urls != 1 or replaced != 1:
        raise ValueError(f"unexpected TabItem schema: labels={labels}, urls={urls}, replaced={replaced}")
    rewritten = b"".join(out)
    parse_message(rewritten)
    return rewritten, replaced


def patch_asset_bytes(data: bytes):
    """Schema-aware rewrite: root field 1 = TabItem; TabItem field 2 = intent URI."""
    nodes = parse_message(data)
    out, entries, replaced = [], 0, 0
    for node in nodes:
        if node[0] == "bytes":
            field, wire = _field_wire(data, node)
            if field == 1 and wire == 2:
                entries += 1
                nested = data[node[3]:node[4]]
                rewritten_nested, count = _rewrite_tab_entry(nested)
                out.append(_encode_length_field(data, node, rewritten_nested))
                replaced += count
            else:
                out.append(data[node[1]:node[4]])
        else:
            finish = node[4] if node[0] == "group" else node[2]
            out.append(data[node[1]:finish])
    if entries == 0 or replaced != entries:
        raise ValueError(f"unexpected tab response structure: entries={entries}, replacements={replaced}")
    rewritten = b"".join(out)
    parse_message(rewritten)
    if rewritten.count(OLD_DOMAIN) != 0 or rewritten.count(NEW_DOMAIN) != replaced:
        raise ValueError("post-rewrite domain count verification failed")
    return rewritten, replaced


def patch_bytes(data: bytes):
    nodes = parse_message(data)
    parts, count = _rewrite_nodes(data, nodes)
    rewritten = b"".join(parts)
    parse_message(rewritten)
    return rewritten, count


def _fsync_dir(path: str):
    fd = os.open(path or ".", os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
    try: os.fsync(fd)
    finally: os.close(fd)


def _atomic_json(path: str, state: dict):
    directory = os.path.dirname(path) or "."
    fd, tmp = tempfile.mkstemp(prefix=".journal-tmp-", dir=directory)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(state, f, sort_keys=True, separators=(",", ":"))
            f.flush(); os.fsync(f.fileno())
        os.replace(tmp, path)
        _fsync_dir(directory)
    except BaseException:
        try: os.unlink(tmp)
        except OSError: pass
        raise


def _regular_nonsymlink(path: str, *, must_exist=False):
    try: st = os.lstat(path)
    except FileNotFoundError:
        if must_exist: raise ValueError(f"required file missing: {path}")
        return False
    if stat.S_ISLNK(st.st_mode) or not stat.S_ISREG(st.st_mode):
        raise ValueError(f"not a regular non-symlink file: {path}")
    return True


def _is_sha(value):
    return isinstance(value, str) and HEX64.fullmatch(value) is not None


def _safe_state(state, root):
    if not isinstance(state, dict) or set(state) != {"version", "phase", "backups", "temp_files", "replacements"}:
        raise ValueError("invalid journal schema")
    if type(state["version"]) is not int or state["version"] != 13:
        raise ValueError("unsupported journal version")
    phase = state["phase"]
    if phase not in {"preparing", "ready", "replacing", "committed"}:
        raise ValueError("invalid journal phase")
    backups, temps, reps = state["backups"], state["temp_files"], state["replacements"]
    if not all(isinstance(x, list) for x in (backups, temps, reps)):
        raise ValueError("journal collections must be lists")
    allowed = {os.path.join(root, n) for n in TARGET_FILES}
    seen_b, seen_t, seen_r = set(), set(), set()
    for b in backups:
        if not isinstance(b, dict) or set(b) != {"filepath", "backup_path", "original_sha"}:
            raise ValueError("invalid backup record")
        fp, bp = b["filepath"], b["backup_path"]
        if fp not in allowed or bp != fp + ".backup" or fp in seen_b:
            raise ValueError("invalid/duplicate backup path")
        if not _is_sha(b["original_sha"]): raise ValueError("invalid original SHA")
        _regular_nonsymlink(fp, must_exist=True)
        _regular_nonsymlink(bp)
        seen_b.add(fp)
    for t in temps:
        if not isinstance(t, dict) or set(t) != {"filepath", "temp_path", "new_sha"}:
            raise ValueError("invalid temp record")
        fp, tp = t["filepath"], t["temp_path"]
        if fp not in allowed or fp in seen_t or not _is_sha(t["new_sha"]):
            raise ValueError("invalid/duplicate temp record")
        if not isinstance(tp, str) or os.path.dirname(tp) != root or os.path.basename(tp) != ".snapdragon-tmp-" + os.path.basename(tp).removeprefix(".snapdragon-tmp-"):
            raise ValueError("invalid temp path")
        suffix = os.path.basename(tp).removeprefix(".snapdragon-tmp-")
        if not re.fullmatch(r"[0-9a-f]{32}", suffix): raise ValueError("invalid temp filename")
        _regular_nonsymlink(tp)
        seen_t.add(fp)
    for r in reps:
        if not isinstance(r, dict) or set(r) != {"filepath", "temp_path", "new_sha"}:
            raise ValueError("invalid replacement record")
        fp = r["filepath"]
        t = next((x for x in temps if x["filepath"] == fp), None)
        if fp not in allowed or fp in seen_r or t is None or r["temp_path"] != t["temp_path"] or r["new_sha"] != t["new_sha"]:
            raise ValueError("invalid replacement mapping")
        seen_r.add(fp)
    if phase in {"ready", "replacing", "committed"}:
        if seen_b != allowed or seen_t != allowed or seen_r != allowed:
            raise ValueError("transaction phase requires all six target records")
    if phase == "preparing" and reps:
        raise ValueError("preparing journal cannot contain replacements")
    return allowed


def _remove(path: str):
    try:
        _regular_nonsymlink(path)
        os.unlink(path)
        _fsync_dir(os.path.dirname(path) or ".")
    except FileNotFoundError:
        pass


def recover(root: str, journal_path: str, state: dict):
    _safe_state(state, root)
    phase = state["phase"]
    backups = {b["filepath"]: b for b in state["backups"]}
    if phase in {"preparing", "ready"}:
        # No replacement is permitted before the replacing phase is durably journaled.
        for fp, b in backups.items():
            if file_sha(fp) != b["original_sha"]:
                raise RuntimeError(f"target changed before replacement phase: {fp}")
            bp = b["backup_path"]
            if os.path.lexists(bp) and file_sha(bp) != b["original_sha"]:
                raise RuntimeError(f"backup SHA mismatch: {bp}")
    elif phase == "replacing":
        restore = []
        for r in state["replacements"]:
            fp, new_sha = r["filepath"], r["new_sha"]
            b = backups[fp]
            current = file_sha(fp)
            bp = b["backup_path"]
            backup_exists = _regular_nonsymlink(bp)
            if backup_exists and file_sha(bp) != b["original_sha"]:
                raise RuntimeError(f"backup SHA mismatch: {bp}")
            if current == b["original_sha"]:
                continue
            if current != new_sha: raise RuntimeError(f"ambiguous target state: {fp}")
            if not backup_exists: raise RuntimeError(f"missing backup for replaced target: {bp}")
            restore.append((fp, bp, b["original_sha"]))
        # Validate all targets/backups before the first rollback write.
        for fp, bp, expected in restore:
            fd, tmp = tempfile.mkstemp(prefix=".snapdragon-restore-", dir=root)
            try:
                with os.fdopen(fd, "wb") as dst, open(bp, "rb") as src:
                    for chunk in iter(lambda: src.read(1024 * 1024), b""): dst.write(chunk)
                    dst.flush(); os.fsync(dst.fileno())
                if file_sha(tmp) != expected: raise RuntimeError("rollback temp SHA mismatch")
                os.replace(tmp, fp); _fsync_dir(root)
                if file_sha(fp) != expected: raise RuntimeError(f"post-rollback SHA mismatch: {fp}")
            finally:
                if os.path.lexists(tmp): _remove(tmp)
    elif phase == "committed":
        for r in state["replacements"]:
            if file_sha(r["filepath"]) != r["new_sha"]:
                raise RuntimeError(f"committed target SHA mismatch: {r['filepath']}")
        for b in state["backups"]:
            if _regular_nonsymlink(b["backup_path"]) and file_sha(b["backup_path"]) != b["original_sha"]:
                raise RuntimeError(f"committed backup SHA mismatch: {b['backup_path']}")
    # Cleanup happens only after successful validation/rollback/commit verification.
    for b in state["backups"]: _remove(b["backup_path"])
    for t in state["temp_files"]: _remove(t["temp_path"])
    _remove(journal_path)


def _load_journal(path):
    _regular_nonsymlink(path, must_exist=True)
    with open(path, "r", encoding="utf-8") as f:
        state = json.load(f)
    return state


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 1:
        print("Usage: python3 patch_tab_response_v13.py <assets_directory>")
        return 2
    root = os.path.realpath(argv[0])
    if not os.path.isdir(root): print("[!] assets directory does not exist"); return 2
    journal = os.path.join(root, JOURNAL_FILENAME)
    lock_path = os.path.join(os.path.dirname(root), ".snapdragon-protobuf-v13.lock")
    if os.path.lexists(journal):
        try: _regular_nonsymlink(journal, must_exist=True)
        except ValueError as e: print(f"[!] refusing journal path: {e}"); return 1
    if os.path.lexists(lock_path):
        try: _regular_nonsymlink(lock_path, must_exist=True)
        except ValueError as e: print(f"[!] refusing lock path: {e}"); return 1
    lock_fd = os.open(lock_path, os.O_RDWR | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0), 0o600)
    try:
        try: fcntl.flock(lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError: print("[!] transaction already running"); return 1
        if os.path.lexists(journal):
            try:
                state = _load_journal(journal)
                recover(root, journal, state)
                print("[+] recovery/cleanup completed; rerun to patch")
                return 0
            except Exception as e:
                print(f"[!] recovery failed; journal/backups retained: {e}")
                return 1
        results = []
        try:
            for name in TARGET_FILES:
                fp = os.path.join(root, name)
                _regular_nonsymlink(fp, must_exist=True)
                original = Path(fp).read_bytes()
                patched, count = patch_asset_bytes(original)
                if count == 0: raise ValueError(f"no valid TabItem URI targets in {name}")
                results.append({"filepath": fp, "original_sha": sha256(original), "new_sha": sha256(patched), "new_data": patched, "count": count, "mode": stat.S_IMODE(os.stat(fp, follow_symlinks=False).st_mode)})
        except Exception as e:
            print(f"[!] preflight failed; no target files changed: {e}")
            return 1
        state = {"version": 13, "phase": "preparing", "backups": [], "temp_files": [], "replacements": []}
        try:
            for r in results:
                bp = r["filepath"] + ".backup"
                if os.path.lexists(bp): raise RuntimeError(f"backup already exists: {bp}")
                state["backups"].append({"filepath": r["filepath"], "backup_path": bp, "original_sha": r["original_sha"]})
                _atomic_json(journal, state)
                fd = os.open(bp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), 0o600)
                with os.fdopen(fd, "wb") as dst, open(r["filepath"], "rb") as src:
                    for chunk in iter(lambda: src.read(1024 * 1024), b""): dst.write(chunk)
                    dst.flush(); os.fsync(dst.fileno())
                _fsync_dir(root)
                if file_sha(bp) != r["original_sha"]: raise RuntimeError(f"backup verification failed: {bp}")
            for r in results:
                tp = os.path.join(root, ".snapdragon-tmp-" + uuid.uuid4().hex)
                state["temp_files"].append({"filepath": r["filepath"], "temp_path": tp, "new_sha": r["new_sha"]})
                _atomic_json(journal, state)
                fd = os.open(tp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), 0o600)
                with os.fdopen(fd, "wb") as f:
                    f.write(r["new_data"]); f.flush(); os.fsync(f.fileno())
                os.chmod(tp, r["mode"], follow_symlinks=False); _fsync_dir(root)
                if file_sha(tp) != r["new_sha"]: raise RuntimeError(f"temp verification failed: {tp}")
            for r in results:
                if file_sha(r["filepath"]) != r["original_sha"]: raise RuntimeError(f"original changed: {r['filepath']}")
            state["replacements"] = [{"filepath": r["filepath"], "temp_path": t["temp_path"], "new_sha": r["new_sha"]} for r, t in zip(results, state["temp_files"])]
            state["phase"] = "ready"; _atomic_json(journal, state)
            state["phase"] = "replacing"; _atomic_json(journal, state)
            for r, t in zip(results, state["temp_files"]):
                fp, tp = r["filepath"], t["temp_path"]
                if file_sha(fp) != r["original_sha"]: raise RuntimeError(f"original changed before replace: {fp}")
                if file_sha(tp) != r["new_sha"]: raise RuntimeError(f"temp changed before replace: {tp}")
                os.replace(tp, fp); _fsync_dir(root)
                if file_sha(fp) != r["new_sha"]: raise RuntimeError(f"post-replace SHA mismatch: {fp}")
            state["phase"] = "committed"; _atomic_json(journal, state)
        except BaseException as e:
            print(f"[!] transaction error: {e}; attempting recovery")
            try: recover(root, journal, state)
            except Exception as re: print(f"[!] recovery failed; journal/backups retained: {re}")
            if isinstance(e, KeyboardInterrupt): raise
            return 1
        try:
            recover(root, journal, state)
        except Exception as e:
            print(f"[!] committed, cleanup needs attention; journal/backups retained: {e}")
            return 1
        print(f"[+] SUCCESS: {len(results)} files patched ({sum(r['count'] for r in results)} exact fields)")
        return 0
    finally:
        try: fcntl.flock(lock_fd, fcntl.LOCK_UN)
        finally: os.close(lock_fd)

if __name__ == "__main__":
    raise SystemExit(main())