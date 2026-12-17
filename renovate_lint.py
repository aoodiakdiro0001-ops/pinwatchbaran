# -*- coding: utf-8 -*-
"""Catch the Renovate settings that silently stop pin updates."""
import json
import os

RISKY = {
    "updatePinnedDependencies": (False, "pinned dependencies (SHAs) will not be updated"),
    "pinDigests": (False, "digests are not pinned"),
    "enabled": (False, "Renovate is disabled"),
    "rangeStrategy": ("widen", "ranges are widened instead of pinned"),
}
SEVERITY = {"updatePinnedDependencies": "HIGH", "pinDigests": "HIGH",
            "enabled": "HIGH", "rangeStrategy": "MEDIUM"}


def finding(key, severity, detail):
    return {"key": key, "severity": severity, "detail": detail}


def lint_data(data):
    findings = []
    if not isinstance(data, dict):
        return [finding("config", "HIGH", "renovate config is not a JSON object")]
    for key, (bad, why) in RISKY.items():
        if key in data and data[key] == bad:
            findings.append(finding(key, SEVERITY.get(key, "MEDIUM"), why))
    extends = data.get("extends") or []
    if isinstance(extends, list):
        for preset in extends:
            text = str(preset).lower()
            if "disable" in text or "no-pin" in text:
                findings.append(finding("extends", "MEDIUM",
                                        "preset may disable pin updates: " + str(preset)))
    if "pinDigests" not in data and not any("pin" in str(p).lower() for p in extends):
        findings.append(finding("pinDigests", "MEDIUM",
                                "not set: check that your preset pins digests"))
    return findings


def lint(path):
    if not os.path.isfile(path):
        return [finding("file", "HIGH", "renovate config not found: " + path)]
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except ValueError as error:
        return [finding("json", "HIGH", "invalid renovate JSON: %s" % error)]
    return lint_data(data)


def candidate_paths(root):
    return [os.path.join(root, name) for name in
            ("renovate.json", "renovate.json5", ".renovaterc", ".renovaterc.json",
             ".github/renovate.json")
            if os.path.isfile(os.path.join(root, name))]
