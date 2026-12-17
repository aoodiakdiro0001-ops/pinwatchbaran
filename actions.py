# -*- coding: utf-8 -*-
"""Parse and classify GitHub Actions pins (line-based, standard library only)."""
import os
import re

USES = re.compile(
    r"^\s*(?:-\s*)?uses:\s*['\"]?([\w.-]+(?:/[\w.-]+)+)(?:@([^'\"\s#]+))?['\"]?\s*(?:#.*)?$")
DOCKER = re.compile(r"^\s*(?:-\s*)?uses:\s*['\"]?docker://([^'\"\s#]+)['\"]?")
SHA = re.compile(r"^[0-9a-f]{40}$")
SEMVER = re.compile(r"^v?\d+(?:\.\d+){0,2}$")
BRANCHES = ("main", "master", "develop")


def iter_workflow_files(root):
    folder = os.path.join(root, ".github", "workflows")
    if not os.path.isdir(folder):
        return
    for name in sorted(os.listdir(folder)):
        if name.endswith((".yml", ".yaml")):
            yield os.path.join(folder, name)


def parse_uses(line):
    """Return {action, ref, docker} for a `uses:` line, or None."""
    docker = DOCKER.match(line)
    if docker:
        image = docker.group(1)
        if "@sha256:" in image:
            name, ref = image.split("@", 1)
        elif ":" in image.split("/")[-1]:
            name, ref = image.rsplit(":", 1)
        else:
            name, ref = image, ""
        return {"action": "docker://" + name, "ref": ref, "docker": True}
    match = USES.match(line)
    if not match:
        return None
    return {"action": match.group(1), "ref": match.group(2) or "", "docker": False}


def classify(ref):
    """sha | tag | branch | latest | missing."""
    if not ref:
        return "missing"
    if ref.startswith("sha256:"):
        return "sha"
    if SHA.match(ref):
        return "sha"
    if ref == "latest":
        return "latest"
    if ref in BRANCHES or ref.startswith("refs/heads/"):
        return "branch"
    if SEMVER.match(ref):
        return "tag"
    return "tag"


def scan_workflow(path, root):
    entries = []
    with open(path, "r", encoding="utf-8", errors="ignore") as fh:
        for number, line in enumerate(fh, 1):
            parsed = parse_uses(line)
            if parsed is None or parsed["action"].startswith("."):
                continue
            entries.append({
                "file": os.path.relpath(path, root).replace(os.sep, "/"),
                "line": number,
                "action": parsed["action"],
                "ref": parsed["ref"],
                "kind": classify(parsed["ref"]),
                "docker": parsed["docker"],
            })
    return entries


def audit(root):
    """Every action reference in the repository's workflows."""
    entries = []
    for path in iter_workflow_files(root):
        entries.extend(scan_workflow(path, root))
    return entries


def summarize(entries):
    counts = {}
    for entry in entries:
        counts[entry["kind"]] = counts.get(entry["kind"], 0) + 1
    mutable = [entry for entry in entries if entry["kind"] in ("branch", "latest", "missing")]
    tags = [entry for entry in entries if entry["kind"] == "tag"]
    return {"total": len(entries), "counts": counts, "mutable": mutable,
            "tag_pinned": tags, "sha_pinned": [e for e in entries if e["kind"] == "sha"]}
