# -*- coding: utf-8 -*-
"""Tests for pinwatchbaran - standard library only, no network."""
import contextlib
import io
import json
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

import actions  # noqa: E402
import batch_pr  # noqa: E402
import manifests  # noqa: E402
import pinwatchbaran as cli  # noqa: E402
import renovate_lint  # noqa: E402

SHA = "a" * 40
WORKFLOW = """name: ci
on: push
jobs:
  build:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/cache@%s # v4.0.2
      - uses: some/action@main
      - uses: docker://alpine:3.19
      - uses: ./local-action
""" % SHA


def write(tmp, rel, text):
    path = os.path.join(tmp, rel)
    os.makedirs(os.path.dirname(path) or tmp, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)
    return path


class ActionsTests(unittest.TestCase):
    def test_parse_uses(self):
        self.assertEqual(actions.parse_uses("      - uses: actions/checkout@v4"),
                         {"action": "actions/checkout", "ref": "v4", "docker": False})
        self.assertEqual(actions.parse_uses("        uses: actions/cache@%s # v4" % SHA),
                         {"action": "actions/cache", "ref": SHA, "docker": False})
        local = actions.parse_uses("        uses: ./local-action")
        self.assertTrue(local["action"].startswith("."))
        docker = actions.parse_uses("      - uses: docker://alpine:3.19")
        self.assertTrue(docker["docker"])
        self.assertEqual(docker["ref"], "3.19")

    def test_classify(self):
        self.assertEqual(actions.classify(SHA), "sha")
        self.assertEqual(actions.classify("v4"), "tag")
        self.assertEqual(actions.classify("v4.1.2"), "tag")
        self.assertEqual(actions.classify("main"), "branch")
        self.assertEqual(actions.classify("latest"), "latest")
        self.assertEqual(actions.classify(""), "missing")
        self.assertEqual(actions.classify("sha256:abc"), "sha")

    def test_audit_and_summary(self):
        with tempfile.TemporaryDirectory() as tmp:
            write(tmp, ".github/workflows/ci.yml", WORKFLOW)
            entries = actions.audit(tmp)
            summary = actions.summarize(entries)
        self.assertEqual(summary["total"], 4)
        self.assertEqual([item["action"] for item in summary["mutable"]], ["some/action"])
        self.assertEqual(len(summary["tag_pinned"]), 2)
        self.assertEqual(len(summary["sha_pinned"]), 1)


class ManifestsTests(unittest.TestCase):
    def test_package_manager(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(manifests.package_manager(tmp), [])
            write(tmp, "package.json", json.dumps({"name": "x"}))
            self.assertEqual(manifests.package_manager(tmp)[0]["severity"], "LOW")
            write(tmp, "package.json", json.dumps({"packageManager": "pnpm@9.1.0"}))
            self.assertEqual(manifests.package_manager(tmp)[0]["severity"], "MEDIUM")
            write(tmp, "package.json",
                  json.dumps({"packageManager": "pnpm@9.1.0+sha512.abc"}))
            self.assertEqual(manifests.package_manager(tmp), [])

    def test_rust_toolchain(self):
        with tempfile.TemporaryDirectory() as tmp:
            write(tmp, "rust-toolchain.toml", 'channel = "stable"\n')
            self.assertEqual(manifests.rust_toolchain(tmp)[0]["severity"], "MEDIUM")
            write(tmp, "rust-toolchain.toml", 'channel = "1.83.0"\n')
            self.assertEqual(manifests.rust_toolchain(tmp), [])

    def test_dockerfile_images(self):
        with tempfile.TemporaryDirectory() as tmp:
            write(tmp, "Dockerfile",
                  "FROM alpine:latest\nFROM node:20\nFROM scratch\n"
                  "FROM x@sha256:abc\n")
            findings = manifests.dockerfile_images(tmp)
        severities = [item["severity"] for item in findings]
        self.assertEqual(severities, ["HIGH", "LOW"])


class RenovateTests(unittest.TestCase):
    def test_risky_settings(self):
        findings = renovate_lint.lint_data({
            "updatePinnedDependencies": False, "pinDigests": False, "enabled": False})
        keys = {item["key"]: item["severity"] for item in findings}
        self.assertEqual(keys.get("updatePinnedDependencies"), "HIGH")
        self.assertEqual(keys.get("pinDigests"), "HIGH")
        self.assertEqual(keys.get("enabled"), "HIGH")

    def test_pin_digests_unset(self):
        findings = renovate_lint.lint_data({"extends": ["config:recommended"]})
        self.assertIn("pinDigests", {item["key"] for item in findings})

    def test_clean_config(self):
        self.assertEqual(renovate_lint.lint_data({"pinDigests": True}), [])

    def test_invalid_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = write(tmp, "renovate.json", "{broken")
            self.assertEqual(renovate_lint.lint(path)[0]["severity"], "HIGH")


class BatchTests(unittest.TestCase):
    def test_rewrite_line_keeps_the_comment(self):
        line = "      - uses: actions/cache@v4 # keep me\n"
        rewritten = batch_pr.rewrite_line(line, "actions/cache", "v4", SHA)
        self.assertIn("actions/cache@" + SHA, rewritten)
        self.assertIn("# keep me", rewritten)
        self.assertTrue(rewritten.endswith("\n"))

    def test_apply_updates_dry_run_then_write(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = write(tmp, ".github/workflows/ci.yml",
                         "steps:\n  - uses: actions/checkout@v4\n")
            updates = [{"file": ".github/workflows/ci.yml", "line": 2,
                        "action": "actions/checkout", "old": "v4", "new": SHA}]
            self.assertEqual(len(batch_pr.apply_updates(tmp, updates, dry_run=True)), 1)
            with open(path, encoding="utf-8") as fh:
                self.assertIn("@v4", fh.read())
            batch_pr.apply_updates(tmp, updates, dry_run=False)
            with open(path, encoding="utf-8") as fh:
                self.assertIn("@" + SHA, fh.read())

    def test_resolve_sha_and_cache(self):
        cache = {}
        calls = []

        def fake(command):
            calls.append(command)
            return "%s\trefs/tags/v4\n%s\trefs/tags/v4^{}\n" % ("b" * 40, SHA)

        self.assertEqual(batch_pr.resolve_sha("actions/checkout", "v4", cache, fake), SHA)
        self.assertEqual(batch_pr.resolve_sha("actions/checkout", "v4", cache, fake), SHA)
        self.assertEqual(len(calls), 1)

    def test_plan_updates_with_fake_remote(self):
        with tempfile.TemporaryDirectory() as tmp:
            write(tmp, ".github/workflows/ci.yml",
                  "steps:\n  - uses: actions/checkout@v4\n  - uses: x/y@%s\n" % SHA)
            updates = batch_pr.plan_updates(
                tmp, ls_remote=lambda command: "%s\trefs/tags/v4\n" % ("c" * 40))
            self.assertEqual(len(updates), 1)
            self.assertEqual(updates[0]["action"], "actions/checkout")


class CliTests(unittest.TestCase):
    def test_audit_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            write(tmp, ".github/workflows/ci.yml", WORKFLOW)
            buffer = io.StringIO()
            with contextlib.redirect_stdout(buffer):
                code = cli.main(["audit", tmp, "--json"])
            rows = json.loads(buffer.getvalue())
        self.assertEqual(code, 1)  # a branch-pinned action exists
        self.assertEqual(rows[0]["counts"]["branch"], 1)

    def test_audit_exit_zero_when_all_pinned(self):
        with tempfile.TemporaryDirectory() as tmp:
            write(tmp, ".github/workflows/ci.yml",
                  "steps:\n  - uses: actions/checkout@%s\n" % SHA)
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(cli.main(["audit", tmp]), 0)

    def test_renovate_exit_code(self):
        with tempfile.TemporaryDirectory() as tmp:
            write(tmp, "renovate.json",
                  json.dumps({"updatePinnedDependencies": False, "pinDigests": True}))
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(cli.main(["renovate", tmp]), 1)

    def test_manifests_exit_code(self):
        with tempfile.TemporaryDirectory() as tmp:
            write(tmp, "Dockerfile", "FROM alpine:latest\n")
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(cli.main(["manifests", tmp]), 1)

    def test_pr_dry_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            write(tmp, ".github/workflows/ci.yml",
                  "steps:\n  - uses: actions/checkout@v4\n")
            buffer = io.StringIO()
            with contextlib.redirect_stdout(buffer):
                code = cli.main(["pr", tmp, "--no-resolve"])
            output = buffer.getvalue()
        self.assertEqual(code, 0)
        self.assertIn("nothing to pin", output)


if __name__ == "__main__":
    unittest.main()
