#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""pinwatchbaran - keep every action and toolchain pinned, with one grouped PR.

    pinwatchbaran audit ~/repos/*
    pinwatchbaran manifests ~/repos/*
    pinwatchbaran renovate ~/repos/*
    pinwatchbaran sync ~/repos/* --dry-run
    pinwatchbaran pr ~/repos/app --branch chore/pin-sync --push

Python 3.8+ standard library only. No API key: SHAs come from `git ls-remote`.
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import actions  # noqa: E402
import batch_pr  # noqa: E402
import manifests  # noqa: E402
import renovate_lint  # noqa: E402

VERSION = "1.0.0"


def expand(roots):
    """Turn ~/repos/* style arguments into existing directories."""
    result = []
    for pattern in roots or ["."]:
        pattern = os.path.expanduser(pattern)
        if any(char in pattern for char in "*?["):
            import glob
            result.extend(sorted(path for path in glob.glob(pattern) if os.path.isdir(path)))
        elif os.path.isdir(pattern):
            result.append(pattern)
    return result


def cmd_audit(args):
    rows = []
    for root in expand(args.roots):
        summary = actions.summarize(actions.audit(root))
        rows.append({"root": root, "total": summary["total"], "counts": summary["counts"],
                     "mutable": summary["mutable"], "tag_pinned": summary["tag_pinned"]})
    if args.json:
        print(json.dumps(rows, ensure_ascii=False, indent=2))
    else:
        print("pinwatchbaran %s - action pins" % VERSION)
        for row in rows:
            print("%-40s %3d pin(s)  %s" % (row["root"][:40], row["total"], row["counts"]))
            for item in row["mutable"]:
                print("   MUTABLE %s:%d %s@%s (%s)" % (
                    item["file"], item["line"], item["action"], item["ref"], item["kind"]))
            for item in row["tag_pinned"][:10]:
                print("   TAG     %s:%d %s@%s" % (
                    item["file"], item["line"], item["action"], item["ref"]))
    return 1 if any(row["mutable"] for row in rows) else 0


def cmd_manifests(args):
    findings = []
    for root in expand(args.roots):
        for item in manifests.audit(root):
            findings.append(dict(item, root=root))
    if args.json:
        print(json.dumps(findings, ensure_ascii=False, indent=2))
    else:
        print("pinwatchbaran %s - manifest pins" % VERSION)
        for item in findings:
            print("[%-6s] %s:%d %s = %s  (%s)" % (
                item["severity"], item["file"], item["line"], item["kind"],
                item["value"] or "-", item["detail"]))
        if not findings:
            print("nothing floating.")
    return 1 if any(item["severity"] in ("HIGH", "MEDIUM") for item in findings) else 0


def cmd_renovate(args):
    findings = []
    for root in expand(args.roots):
        paths = renovate_lint.candidate_paths(root)
        if not paths:
            findings.append({"root": root, "key": "file", "severity": "LOW",
                             "detail": "no renovate config in " + root})
            continue
        for path in paths:
            for item in renovate_lint.lint(path):
                findings.append(dict(item, root=root, file=os.path.basename(path)))
    if args.json:
        print(json.dumps(findings, ensure_ascii=False, indent=2))
    else:
        print("pinwatchbaran %s - renovate blind spots" % VERSION)
        for item in findings:
            print("[%-6s] %s %s  (%s)" % (item["severity"], item.get("file", ""),
                                         item["key"], item["detail"]))
        if not findings:
            print("no blind spot found.")
    return 1 if any(item["severity"] == "HIGH" for item in findings) else 0


def cmd_sync(args):
    total = 0
    for root in expand(args.roots):
        resolver = None if args.no_resolve else None
        updates = batch_pr.plan_updates(root, ls_remote=None if not args.no_resolve else
                                        (lambda command: ""))
        print("%s: %d update(s) proposed" % (root, len(updates)))
        for item in updates[:20]:
            print("   %s:%d %s  %s -> %s" % (item["file"], item["line"], item["action"],
                                            item["old"], item["new"][:12]))
        if args.write and updates:
            changed = batch_pr.apply_updates(root, updates, dry_run=False)
            print("   written: %d" % len(changed))
            total += len(changed)
    return 0 if not args.write or total else 0


def cmd_pr(args):
    root = os.path.abspath(os.path.expanduser(args.root))
    updates = batch_pr.plan_updates(root, ls_remote=None if not args.no_resolve else
                                    (lambda command: ""))
    if not updates:
        print("nothing to pin in " + root)
        return 0
    plan = batch_pr.prepare_branch(root, args.branch, updates, dry_run=not args.push)
    print(json.dumps(plan, ensure_ascii=False, indent=2))
    if args.push:
        result = batch_pr.push_and_open_pr(
            root, args.branch,
            "chore: pin %d action reference(s)" % len(updates),
            "Pinned by pinwatchbaran (tag -> commit SHA). One grouped PR instead of many.\n",
            dry_run=False)
        print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="pinwatchbaran",
        description="Audit and pin GitHub Actions, toolchains and base images.")
    parser.add_argument("--version", action="version", version="pinwatchbaran " + VERSION)
    sub = parser.add_subparsers(dest="command")

    audit = sub.add_parser("audit", help="classify every action pin")
    audit.add_argument("roots", nargs="*")
    audit.add_argument("--json", action="store_true")

    manifests_cmd = sub.add_parser("manifests", help="packageManager, rust-toolchain, Dockerfile")
    manifests_cmd.add_argument("roots", nargs="*")
    manifests_cmd.add_argument("--json", action="store_true")

    renovate = sub.add_parser("renovate", help="blind spots in renovate.json")
    renovate.add_argument("roots", nargs="*")
    renovate.add_argument("--json", action="store_true")

    sync = sub.add_parser("sync", help="propose tag -> SHA rewrites (dry run by default)")
    sync.add_argument("roots", nargs="*")
    sync.add_argument("--write", action="store_true")
    sync.add_argument("--no-resolve", action="store_true")

    pr = sub.add_parser("pr", help="one grouped branch/PR per repository")
    pr.add_argument("root")
    pr.add_argument("--branch", default="chore/pin-sync")
    pr.add_argument("--push", action="store_true")
    pr.add_argument("--no-resolve", action="store_true")

    args = parser.parse_args(argv)
    if args.command == "audit":
        return cmd_audit(args)
    if args.command == "manifests":
        return cmd_manifests(args)
    if args.command == "renovate":
        return cmd_renovate(args)
    if args.command == "sync":
        return cmd_sync(args)
    if args.command == "pr":
        return cmd_pr(args)
    parser.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
