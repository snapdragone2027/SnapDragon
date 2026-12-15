#!/usr/bin/env python3
"""Patch the YouTube adapter factory without splitting invoke/move-result pairs."""
from pathlib import Path
import re
import sys

INVOKE = "invoke-static {v6}, Lo/asa;->c(Landroid/content/Context;)I"
AFTER_REMAP = re.compile(r"invoke-static \{(?:v6|p\d+)\}, Lo/asa;->c\(Landroid/content/Context;\)I")
PACKAGE = "com.snapdragon.customer"


def die(message):
    raise SystemExit(message)


def method_bounds(source):
    starts = list(re.finditer(r"(?m)^\.method public static create\([^\n]*$", source))
    if len(starts) != 1:
        die(f"Expected exactly one public static create method; found {len(starts)}")
    end = re.search(r"(?m)^\.end method\s*$", source[starts[0].end():])
    if not end:
        die("Factory create method is unterminated")
    a = starts[0].start()
    b = starts[0].end() + end.end()
    return a, b, source[a:b]


def parameter_words(descriptor):
    words = i = 0
    while i < len(descriptor):
        c = descriptor[i]
        if c in "ZBSCIF":
            words += 1
            i += 1
        elif c in "JD":
            words += 2
            i += 1
        elif c == "L":
            j = descriptor.find(";", i)
            if j < 0:
                die("Malformed object parameter descriptor")
            words += 1
            i = j + 1
        elif c == "[":
            i += 1
            while i < len(descriptor) and descriptor[i] == "[":
                i += 1
            if i >= len(descriptor):
                die("Malformed array parameter descriptor")
            if descriptor[i] == "L":
                j = descriptor.find(";", i)
                if j < 0:
                    die("Malformed array object parameter descriptor")
                i = j + 1
            else:
                i += 1
            words += 1
        else:
            die("Unsupported parameter descriptor: " + descriptor[i:])
    return words


def allocate(method, extra):
    header = re.search(r"(?m)^\.method\s+([^\n]+)$", method)
    signature = header.group(1).split()[-1]
    params = re.search(r"\((.*?)\)", signature)
    if not params:
        die("Cannot parse method parameter descriptor")
    ins = parameter_words(params.group(1))
    loc = re.search(r"(?m)^(\s*)\.locals\s+(\d+)\s*$", method)
    regs = re.search(r"(?m)^(\s*)\.registers\s+(\d+)\s*$", method)
    if bool(loc) == bool(regs):
        die("Method must have exactly one .locals or .registers directive")
    if loc:
        old_locals = int(loc.group(2))
        old_total = old_locals + ins
        new_locals = old_locals + extra
        method = method[:loc.start(2)] + str(new_locals) + method[loc.end(2):]
    else:
        old_total = int(regs.group(2))
        old_locals = old_total - ins
        if old_locals < 0:
            die("Invalid .registers count")
        new_locals = old_locals + extra
        new_total = old_total + extra
        method = method[:regs.start(2)] + str(new_total) + method[regs.end(2):]

    def remap(match):
        n = int(match.group(1))
        return f"p{n-old_locals}" if old_locals <= n < old_total else match.group(0)

    method = re.sub(r"\bv(\d+)\b", remap, method)
    return method, old_locals, new_locals, new_locals + ins, old_total


def next_executable(lines, index):
    for i in range(index + 1, len(lines)):
        s = lines[i].strip()
        if not s or s.startswith("#") or s.startswith(".line "):
            continue
        return i, s
    return None, None


def add_legacy_interface_to_compat_proxy(method, index_reg):
    """Add the legacy interface only to the Compat proxy's fall-through array."""
    branch_matches = list(re.finditer(
        r"(?m)^[ \t]*if-eqz\s+v\d+,\s*:cond_1\s*(?:\r?\n|$)", method
    ))
    if len(branch_matches) != 1:
        die(f"Expected exactly one if-eqz branch to :cond_1; found {len(branch_matches)}")

    label_matches = list(re.finditer(r"(?m)^[ \t]*:cond_1[ \t]*$", method))
    if len(label_matches) != 1:
        die(f"Expected exactly one standalone :cond_1 label; found {len(label_matches)}")

    branch, label = branch_matches[0], label_matches[0]
    if branch.end() > label.start():
        die("Compat fall-through section ends before its :cond_1 target")

    section = method[branch.end():label.start()]
    compat_desc = "Lcom/snapdragon/dataadapter/IYouTubeDataAdapterCompat;"
    legacy_desc = "Lcom/snapdragon/dataadapter/IYouTubeDataAdapter;"
    arrays = list(re.finditer(
        r"(?m)^[ \t]*new-array\s+(v\d+),\s*(v\d+),\s*\[Ljava/lang/Class;[ \t]*$",
        section
    ))
    candidates = []
    for array in arrays:
        array_reg, size_reg = array.group(1), array.group(2)
        tail = section[array.end():]
        class_pattern = (
            rf"(?m)^[ \t]*const-class\s+(v\d+),\s*{re.escape(compat_desc)}[ \t]*$"
        )
        class_matches = list(re.finditer(class_pattern, tail))
        for class_index, class_match in enumerate(class_matches):
            class_reg = class_match.group(1)
            next_class_start = (
                class_matches[class_index + 1].start()
                if class_index + 1 < len(class_matches) else len(tail)
            )
            after_class = tail[class_match.end():next_class_start]
            aput_pattern = (
                rf"(?m)^[ \t]*aput-object\s+{re.escape(class_reg)},"
                rf"\s*{re.escape(array_reg)},\s*v0[ \t]*$"
            )
            for _ in re.finditer(aput_pattern, after_class):
                candidates.append((array, size_reg, class_reg))

    if len(candidates) != 1:
        die(f"Expected exactly one Compat interface array insertion in fall-through section; found {len(candidates)}")

    array, size_reg, class_reg = candidates[0]
    proxy_match = re.search(r"Ljava/lang/reflect/Proxy;->newProxyInstance\(", section[array.end():])
    if not proxy_match:
        die("Compat interface array is not connected to Proxy.newProxyInstance")
    proxy_abs = array.end() + proxy_match.start()
    if legacy_desc in section[array.start():proxy_abs]:
        die("Legacy interface is already present in the Compat proxy array")

    if index_reg < 0 or index_reg > 255:
        die(f"Invalid allocated register for interface index one: v{index_reg}")
    index_const = f"const/4 v{index_reg}, 0x1" if index_reg <= 15 else f"const/16 v{index_reg}, 0x1"
    size_const = f"const/4 {size_reg}, 0x2" if int(size_reg[1:]) <= 15 else f"const/16 {size_reg}, 0x2"

    # Resize only the Compat array, before new-array reads its size register.
    array_abs = branch.end() + array.start()
    method = method[:array_abs] + "    " + size_const + "\n" + method[array_abs:]

    # Recompute offsets, then append the legacy class at index one after Compat index zero.
    branch = re.search(r"(?m)^[ \t]*if-eqz\s+v\d+,\s*:cond_1\s*(?:\r?\n|$)", method)
    label = re.search(r"(?m)^[ \t]*:cond_1[ \t]*$", method)
    section = method[branch.end():label.start()]
    class_pattern = (
        rf"(?m)^[ \t]*const-class\s+{re.escape(class_reg)},"
        rf"\s*{re.escape(compat_desc)}[ \t]*$"
    )
    class_line = re.search(class_pattern, section)
    if not class_line:
        die("Compat class literal disappeared while resizing its array")
    after_class = section[class_line.end():]
    aput_line = re.search(
        rf"(?m)^[ \t]*aput-object\s+{re.escape(class_reg)},"
        rf"\s*{re.escape(array.group(1))},\s*v0[ \t]*$",
        after_class
    )
    if not aput_line:
        die("Compat interface index-zero insertion disappeared while resizing its array")
    insert_at = branch.end() + class_line.end() + aput_line.end()
    additions = (
        f"\n    const-class {class_reg}, {legacy_desc}"
        f"\n    {index_const}"
        f"\n    aput-object {class_reg}, {array.group(1)}, v{index_reg}"
    )
    method = method[:insert_at] + additions + method[insert_at:]

    # Verify the fall-through; the :cond_1 legacy branch is outside this slice.
    branch = re.search(r"(?m)^[ \t]*if-eqz\s+v\d+,\s*:cond_1\s*(?:\r?\n|$)", method)
    label = re.search(r"(?m)^[ \t]*:cond_1[ \t]*$", method)
    section = method[branch.end():label.start()]
    compat_pos = section.find(compat_desc)
    legacy_entry = section.find(f"const-class {class_reg}, {legacy_desc}")
    if compat_pos < 0 or legacy_entry <= compat_pos:
        die("Compat fall-through must contain Compat then legacy interface entries")
    if f"aput-object {class_reg}, {array.group(1)}, v{index_reg}" not in section:
        die("Legacy interface was not inserted at array index one")
    if size_const not in section:
        die("Compat proxy interface array must have length two")
    return method


def main():
    if len(sys.argv) != 2:
        die("usage: patch-youtube-adapter-version-compat.py DECODED_DIR")
    root = Path(sys.argv[1])
    files = sorted(root.glob("smali*/com/snaptube/dataadapter/plugin/YouTubeDataAdapterProxy$Factory.smali"))
    if len(files) != 1:
        die(f"Expected exactly one YouTubeDataAdapterProxy$Factory.smali; found {len(files)}")
    target = files[0]
    source = target.read_text(encoding="utf-8")
    for item in ("Lcom/snapdragon/dataadapter/IYouTubeDataAdapterCompat;",
                 "Lcom/snapdragon/dataadapter/IYouTubeDataAdapter;"):
        if item not in source:
            die("Missing migrated adapter descriptor: " + item)
    if ":cond_1" not in source:
        die("Expected :cond_1 branch label is missing")
    if f'"{PACKAGE}"' in source:
        die("SnapDragon adapter compatibility guard already exists; refusing duplicate patch")

    start, end, method = method_bounds(source)
    lines = method.splitlines(keepends=True)
    invokes = [i for i, line in enumerate(lines) if line.strip() == INVOKE]
    if len(invokes) != 1:
        die(f"Expected exactly one versionCode invoke; found {len(invokes)}")
    invoke_i = invokes[0]
    result_i, result_line = next_executable(lines, invoke_i)
    if result_i is None or not re.fullmatch(r"move-result\s+v\d+", result_line):
        die("VersionCode invoke is not immediately followed by move-result")

    method, old_locals, new_locals, total_regs, old_total = allocate(method, 4)
    context_source = f"p{6-old_locals}" if old_locals <= 6 < old_total else "v6"
    lines = method.splitlines(keepends=True)
    invokes = [i for i, line in enumerate(lines) if AFTER_REMAP.search(line)]
    if len(invokes) != 1:
        die("VersionCode invoke could not be located after register allocation")
    invoke_i = invokes[0]
    result_i, result_line = next_executable(lines, invoke_i)
    if result_i is None or not re.fullmatch(r"move-result\s+v\d+", result_line):
        die("Invoke/move-result adjacency changed during register allocation")

    ctx, pkg, literal = old_locals, old_locals + 1, old_locals + 2
    lines.insert(invoke_i, f"    move-object v{ctx}, {context_source}\n")
    invoke_i += 1
    result_i += 1
    guard = [
        f"    invoke-virtual {{v{ctx}}}, Landroid/content/Context;->getPackageName()Ljava/lang/String;\n",
        f"    move-result-object v{pkg}\n",
        f'    const-string v{literal}, "{PACKAGE}"\n',
        f"    invoke-virtual {{v{literal}, v{pkg}}}, Ljava/lang/String;->equals(Ljava/lang/Object;)Z\n",
        f"    move-result v{pkg}\n",
        f"    if-eqz v{pkg}, :cond_1\n",
    ]
    lines[result_i + 1:result_i + 1] = guard
    updated = "".join(lines)
    updated = add_legacy_interface_to_compat_proxy(updated, new_locals - 1)

    check = updated.splitlines()
    invoke_i = next(i for i, line in enumerate(check) if AFTER_REMAP.search(line))
    _, following = next_executable(check, invoke_i)
    if not following or not re.fullmatch(r"move-result\s+v\d+", following):
        die("Verifier invariant failed: invoke-static must be immediately followed by move-result")
    for match in re.finditer(r"\bv(\d+)\b", updated):
        if int(match.group(1)) >= total_regs:
            die("Register outside declared method register file: " + match.group(0))
    if updated.count(f'const-string v{literal}, "{PACKAGE}"') != 1:
        die("Package guard verification failed")
    if updated.count(f"if-eqz v{pkg}, :cond_1") != 1:
        die("SnapDragon fall-through / legacy cond_1 branch verification failed")

    target.write_text(source[:start] + updated + source[end:], encoding="utf-8")
    print(f"Factory register allocation: .locals {old_locals} -> {new_locals}")
    print("PASS: original invoke-static/move-result pair preserved.")
    print("=== YouTubeDataAdapterProxy$Factory.create AFTER PATCH ===")
    print(updated)


if __name__ == "__main__":
    main()
