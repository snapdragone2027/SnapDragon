#!/usr/bin/env python3
"""Static Smali route inventory. Matches are references, not proof of runtime traffic."""
import argparse, csv, json, re
from pathlib import Path
from urllib.parse import urlsplit

HOST_RE = re.compile(r'(?i)(?:https?://)?([a-z0-9-]+(?:\.[a-z0-9-]+)+)(?::\d+)?')
PATH_RE = re.compile(r'(?<![A-Za-z0-9])/(?!/)[A-Za-z0-9_%{}.$-]+(?:/[A-Za-z0-9_%{}.$-]+)*')
NETWORK_RE = re.compile(
    r'(?:invoke-\w+.*(?:L(?:okhttp3|retrofit2|java/net/HttpURLConnection|'
    r'com/android/volley|com/squareup/okhttp|org/apache/http)/|'
    r'->(?:httpGet[A-Za-z0-9_$]*|httpPost[A-Za-z0-9_$]*|performRequest|'
    r'newCall|enqueue|execute|setRequestMethod|url|method)\()|'
    r'\.annotation runtime Lretrofit2/http/)'
)
SECRET_RE = re.compile(r'(?i)(password|passwd|access[_-]?token|refresh[_-]?token|authorization|client[_-]?secret|api[_-]?key)')
QUERY_SECRET_RE = re.compile(r'(?i)([?&](?:key|api_key|token|access_token|refresh_token|sig|signature|auth|authorization|client_secret)=)[^&\s"]+')
SMALI_STRING_RE = re.compile(r'const-string(?:/jumbo)?\s+[^,]+,\s+"((?:\\.|[^"\\])*)"')

def decode_smali_string(value):
    return value.replace(r'\"','"').replace(r'\\','\\')

def safe_literal(value):
    return QUERY_SECRET_RE.sub(r'\1[REDACTED]', value)[:700]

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
    host_values, path_values, url_pairs = set(), set(), set()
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
                safe = safe_literal(value)
                hosts = HOST_RE.findall(value)
                paths = PATH_RE.findall(value)
                for host in hosts:
                    host_values.add(host.lower())
                    rows.append({"kind":"host","value":host.lower(),"file":rel,"line":no,
                                 "method":current_method,"string":safe})
                for path in paths:
                    if path == "/" or path.startswith("/storage/") or path.startswith("/data/"):
                        continue
                    path_values.add(path)
                    rows.append({"kind":"path","value":path,"file":rel,"line":no,
                                 "method":current_method,"string":safe})
                parsed = urlsplit(value if "://" in value else "")
                if parsed.hostname and parsed.path and parsed.path != "/":
                    url_pairs.add((parsed.hostname.lower(), parsed.path))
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
        "host_reference_rows":sum(r["kind"]=="host" for r in rows),
        "distinct_hosts":sorted(host_values),
        "path_reference_rows":sum(r["kind"]=="path" for r in rows),
        "distinct_path_values":sorted(path_values),
        "literal_host_path_pairs":[{"host":h,"path":p} for h,p in sorted(url_pairs)],
        "network_call_candidate_rows":len(network_rows),
        "manifest_component_rows":manifest_rows,
        "evidence_limit":"Static references/candidates only; no runtime traffic or successful server response is asserted.",
        "unresolved_limit":"Reflection, dynamically assembled strings, native code, remote config values, and runtime-only URLs may be unresolved."
    }
    (out/"smali-route-audit.json").write_text(json.dumps({"summary":report,"references":rows,"network_candidates":network_rows},indent=2),encoding="utf-8")
    md = [
        "# Reference 2 — Smali route and call-site inventory","",
        f"- Smali files scanned: **{len(files)}**",
        f"- Host reference rows: **{report['host_reference_rows']}**",
        f"- Distinct hosts: **{len(host_values)}**",
        f"- Path reference rows: **{report['path_reference_rows']}**",
        f"- Distinct path values: **{len(path_values)}**",
        f"- Literal host/path pairs: **{len(url_pairs)}**",
        f"- Narrow network-call candidates: **{len(network_rows)}**",
        f"- Manifest integration points: **{len(manifest_rows)}**","",
        "## Evidence limits",
        report["evidence_limit"], report["unresolved_limit"], "",
        "A string or call candidate is not enough to prove that a request executes. Confirm the caller chain, request construction, response parsing, authentication, and feature-level fallback before changing any endpoint.",
        "Credential-like query values are redacted. Secrets and credential-like strings are excluded from this report."
    ]
    (out/"README.md").write_text("\n".join(md)+"\n",encoding="utf-8")
    print("\n".join(md))
if __name__ == "__main__":
    import xml.etree.ElementTree as ET
    main()
