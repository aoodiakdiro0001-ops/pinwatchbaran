# -*- coding: utf-8 -*-
"""Resolve mutable action tags to commit SHAs and group them into one PR."""
import os
import re
import subprocess

USES_REF = re.compile(r"(uses:\s*['\"]?[\w.-]+(?:/[\w.-]+)+)@([^'\"\s#]+)(['\"]?)(\s*(?:#.*)?)$")
CACHE_NAME = ".pinwatch-cache.json"


def load_cache(path):
    import json
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save_cache(path, cache):
    import json
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(cache, fh, indent=2, sort_keys=True)
        fh.write("\n")


def resolve_sha(action, ref, cache=None, ls_remote=None, now=None):
    """Resolve owner/repo@ref to a 40-char SHA (cached, no API key)."""
    key = action + "@" + ref
    cache = cache if cache is not None else {}
    if key in cache:
        return cache[key]
    command = ["git", "ls-remote", "https://github.com/" + action, "refs/tags/" + ref,
               "refs/tags/" + ref + "^{}", "refs/heads/" + ref]
    try:
        output = (ls_remote or (lambda cmd: subprocess.run(
            cmd, capture_output=True, text=True, timeout=30).stdout))(command)
    except (OSError, subprocess.SubprocessError):
        return None
    sha = None
    for line in (output or "").splitlines():
        parts = line.split()
        if len(parts) == 2 and parts[1].endswith("^{}"):
            sha = parts[0]
            break
        if len(parts) == 2 and sha is None:
            sha = parts[0]
    if sha:
        cache[key] = sha
    return sha


def plan_updates(root, cache_path=None, ls_remote=None, limit=100):
    """Propose tag -> SHA rewrites for every mutable workflow pin."""
    import actions
    cache_path = cache_path or os.path.join(root, CACHE_NAME)
    cache = load_cache(cache_path)
    entries = [e for e in actions.audit(root) if e["kind"] == "tag" and not e["docker"]]
    updates = []
    seen = set()
    for entry in entries:
        key = (entry["file"], entry["line"], entry["action"], entry["ref"])
        if key in seen or len(updates) >= limit:
            continue
        seen.add(key)
        sha = resolve_sha(entry["action"], entry["ref"], cache, ls_remote=ls_remote)
        if sha:
            updates.append({"file": entry["file"], "line": entry["line"],
                            "action": entry["action"], "old": entry["ref"],
                            "new": sha})
    save_cache(cache_path, cache)
    return updates


def rewrite_line(line, action, old_ref, new_ref):
    """Replace the ref of one `uses:` line, keeping any trailing comment."""
    pattern = re.compile(r"(uses:\s*['\"]?" + re.escape(action) + r")@" + re.escape(old_ref) +
                         r"([^'\"\s#]*)(['\"]?)(\s*#.*)?$")
    match = pattern.search(line)
    if not match:
        return line
    suffix = match.group(3) or ""
    comment = match.group(4) or ""
    return line[:match.start()] + match.group(1) + "@" + new_ref + suffix + comment + "\n"


def apply_updates(root, updates, dry_run=True):
    """Group every update of one repository into a single working tree change."""
    by_file = {}
    for update in updates:
        by_file.setdefault(update["file"], []).append(update)
    changed = []
    for relative, items in sorted(by_file.items()):
        path = os.path.join(root, relative)
        with open(path, "r", encoding="utf-8", errors="ignore") as fh:
            lines = fh.readlines()
        file_changed = False
        for item in items:
            index = item["line"] - 1
            if 0 <= index < len(lines):
                new_line = rewrite_line(lines[index], item["action"], item["old"], item["new"])
                if new_line != lines[index]:
                    lines[index] = new_line
                    changed.append(dict(item, file=relative))
                    file_changed = True
        if file_changed and not dry_run:
            with open(path, "w", encoding="utf-8") as fh:
                fh.writelines(lines)
    return changed


def prepare_branch(root, branch, updates, dry_run=True):
    """Create one branch, apply every update, commit once. Returns the commit plan."""
    changed = apply_updates(root, updates, dry_run=dry_run)
    if dry_run or not changed:
        return {"branch": branch, "changed": len(changed), "dry_run": dry_run}
    commands = [["git", "-C", root, "checkout", "-b", branch],
                ["git", "-C", root, "add", "-u"]]
    for command in commands:
        subprocess.run(command, check=True, capture_output=True, text=True)
    message = "chore: pin %d action reference(s)\n" % len(changed)
    subprocess.run(["git", "-C", root, "commit", "-m", message], check=True,
                   capture_output=True, text=True)
    return {"branch": branch, "changed": len(changed), "dry_run": False}


def push_and_open_pr(root, branch, title, body, dry_run=True):
    if dry_run:
        return {"pushed": False, "pr": None}
    subprocess.run(["git", "-C", root, "push", "-u", "origin", branch], check=True,
                   capture_output=True, text=True)
    result = subprocess.run(["gh", "pr", "create", "--title", title, "--body", body,
                             "--head", branch], cwd=root, capture_output=True, text=True)
    url = result.stdout.strip() if result.returncode == 0 else None
    return {"pushed": True, "pr": url}
