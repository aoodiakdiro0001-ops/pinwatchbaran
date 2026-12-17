# -*- coding: utf-8 -*-
"""Floating versions outside workflows: packageManager, rust-toolchain, Dockerfile."""
import json
import os
import re

FROM = re.compile(r"^\s*FROM\s+(?:--platform=\S+\s+)?([^\s]+)", re.I)


def finding(path, line, kind, value, severity, detail):
    return {"file": path, "line": line, "kind": kind, "value": value,
            "severity": severity, "detail": detail}


def package_manager(root):
    path = os.path.join(root, "package.json")
    if not os.path.isfile(path):
        return []
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return [finding("package.json", 0, "packageManager", "", "MEDIUM", "unreadable JSON")]
    value = data.get("packageManager")
    if not value:
        return [finding("package.json", 0, "packageManager", "", "LOW",
                        "no packageManager field: the package manager version floats")]
    if "+sha" not in str(value):
        return [finding("package.json", 0, "packageManager", str(value), "MEDIUM",
                        "packageManager without +shaxxx integrity hash")]
    return []


def rust_toolchain(root):
    path = os.path.join(root, "rust-toolchain.toml")
    if not os.path.isfile(path):
        return []
    with open(path, "r", encoding="utf-8", errors="ignore") as fh:
        for number, line in enumerate(fh, 1):
            match = re.match(r"\s*channel\s*=\s*[\"']([^\"']+)[\"']", line)
            if match and match.group(1) in ("stable", "beta", "nightly"):
                return [finding("rust-toolchain.toml", number, "rust-channel",
                                match.group(1), "MEDIUM",
                                "a moving channel: pin an exact toolchain version")]
    return []


def dockerfile_images(root):
    findings = []
    for name in sorted(os.listdir(root)):
        if not (name.startswith("Dockerfile") or name.endswith(".Dockerfile")):
            continue
        path = os.path.join(root, name)
        if not os.path.isfile(path):
            continue
        with open(path, "r", encoding="utf-8", errors="ignore") as fh:
            for number, line in enumerate(fh, 1):
                match = FROM.match(line)
                if not match:
                    continue
                image = match.group(1)
                if image == "scratch" or image.startswith("$"):
                    continue
                if "@sha256:" in image:
                    continue
                tag = image.rsplit(":", 1)[-1] if ":" in image.split("/")[-1] else ""
                severity = "HIGH" if tag in ("", "latest") else "LOW"
                findings.append(finding(name, number, "docker-base", image, severity,
                                        "base image without a digest" if tag not in ("", "latest")
                                        else "floating base image tag"))
    return findings


def audit(root):
    findings = []
    findings.extend(package_manager(root))
    findings.extend(rust_toolchain(root))
    findings.extend(dockerfile_images(root))
    return findings
