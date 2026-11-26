#!/usr/bin/env python3
"""Static Smali route inventory. Matches are references, not proof of runtime traffic."""
import argparse, csv, json, re
from pathlib import Path
import xml.etree.ElementTree as ET

HOST_RE = re.compile(r'(?i)(?:https?://)?(?:[a-z0-9-]+\.)+(?:snaptube\.app|thejeu\.com|firebaseio\.com|snapcleanerapp\.com|falconnet\.app)')
PATH_RE = re.compile(r'(?i)/(?:v\d+/)?(?:sm-video|video|search|bookmark|visit|availability|onlineConfig|config|extract|upgrade|story|api)(?:/[A-Za-z0-9_{}.$%\-]+)*')
NETWORK_RE = re.compile(r'(?:L(?:okhttp3|retrofit2|java/net/HttpURLConnection|com/android/volley)/|->(?:url|method|get|post|put|delete|enqueue|execute|newCall|setRequestMethod)\()')
SECRET_RE = re.compile(r'(?i)(password|passwd|access[_-]?token|refresh[_-]?token|authorization|client[_-]?secret|api[_-]?key)')
SMALI_STRING_RE = re.compile(r'const-string(?:/jumbo)?\s+[^,]+,\s+"((?:\\.|[^"\\])*)"')

def decode_smali_string(value):
    return value.replace(r'\"','"').replace(r'\\','\\')

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    root, out = Path(args.root), Path(args.out)
    if not root.is_dir():
        raise SystemExit(f"Missing decoded Smali root: {root}")
    out.mkdir(parents=True, exist_ok=True)
    files = sorted(root.rglob("*.smali"))
    rows, network_rows = [], []
    host_values, path_values = set(), set()
    for file in files:
        rel = file.relative_to(root).as_posix()
        current_method = ""
        try:
            lines = file.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            continue
        for no, line in enumerate(lines, 1):
            stripped = line.strip()
            if stripped.startswith(".method "):
                current_method = stripped
            elif stripped.startswith(".end method"):
                current_method = ""
            if NETWORK_RE.search(line):
                network_rows.append({
                    "file": rel, "line": no, "method": current_method,
                    "instruction": stripped[:500]
                })
            for match in SMALI_STRING_RE.finditer(line):
                value = decode_smali_string(match.group(1))
                if SECRET_RE.search(value):
                    continue
                hosts = HOST_RE.findall(value)
                paths = PATH_RE.findall(value)
                for host in hosts:
                    host_values.add(host)
                    rows.append({"kind":"host_or_url","value":host,"file":rel,"line":no,
                                 "method":current_method,"string":value[:700]})
                for path in paths:
                    path_values.add(path)
                    rows.append({"kind":"route_path","value":path,"file":rel,"line":no,
                                 "method":current_method,"string":value[:700]})
    manifest_path = root / "AndroidManifest.xml"
    manifest_rows = []
    if manifest_path.exists():
        try:
            tree = ET.parse(manifest_path)
            for elem in tree.iter():
                tag = elem.tag.rsplit("}",1)[-1]
                if tag in {"activity","activity-alias","service","receiver","provider","intent-filter","data"}:
                    attrs = {k.rsplit("}",1)[-1]:v for k,v in elem.attrib.items()}
                    manifest_rows.append({"tag":tag,"attributes":attrs})
        except ET.ParseError as exc:
            manifest_rows.append({"parse_error":str(exc)})
    with (out/"smali-route-references.csv").open("w",newline="",encoding="utf-8") as f:
        w=csv.DictWriter(f,fieldnames=["kind","value","file","line","method","string"])
        w.writeheader(); w.writerows(rows)
    with (out/"smali-network-call-candidates.csv").open("w",newline="",encoding="utf-8") as f:
        w=csv.DictWriter(f,fieldnames=["file","line","method","instruction"])
        w.writeheader(); w.writerows(network_rows)
    report = {
        "scope":"decoded Smali tree and decoded AndroidManifest.xml",
        "smali_files_scanned":len(files),
        "host_or_url_reference_rows":sum(r["kind"]=="host_or_url" for r in rows),
        "distinct_host_or_url_values":sorted(host_values),
        "route_reference_rows":sum(r["kind"]=="route_path" for r in rows),
        "distinct_route_path_values":sorted(path_values),
        "network_call_candidate_rows":len(network_rows),
        "manifest_component_rows":manifest_rows,
        "evidence_limit":"Static references/candidates only; no runtime traffic or successful server response is asserted.",
        "unresolved_limit":"Reflection, dynamically assembled strings, native code, remote config values, and runtime-only URLs may be unresolved."
    }
    (out/"smali-route-audit.json").write_text(json.dumps({"summary":report,"references":rows,"network_candidates":network_rows},indent=2),encoding="utf-8")
    md = [
        "# Reference 2 — Smali route and call-site inventory","",
        f"- Smali files scanned: **{len(files)}**",
        f"- Host/URL reference rows: **{report['host_or_url_reference_rows']}**",
        f"- Distinct host/URL values: **{len(host_values)}**",
        f"- Route-path reference rows: **{report['route_reference_rows']}**",
        f"- Distinct route-path values: **{len(path_values)}**",
        f"- Network-call candidates: **{len(network_rows)}**",
        f"- Manifest integration points: **{len(manifest_rows)}**","",
        "## Evidence limits",
        report["evidence_limit"], report["unresolved_limit"], "",
        "A string or call candidate is not enough to prove that a request executes. Confirm the caller chain, request construction, response parsing, authentication, and feature-level fallback before changing any endpoint.",
        "Secrets and credential-like strings are excluded from this report."
    ]
    (out/"README.md").write_text("\n".join(md)+"\n",encoding="utf-8")
    print("\n".join(md))
if __name__ == "__main__":
    main()
