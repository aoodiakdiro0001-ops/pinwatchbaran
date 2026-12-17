# pinwatchbaran - keep every action and toolchain pinned

**A tag like `actions/checkout@v4` is mutable: the maintainer can move it under you. This audits every `uses:`, resolves tags to commit SHAs with `git ls-remote` (no API key), checks the other floating versions (`packageManager`, `rust-toolchain.toml`, `Dockerfile` base images), finds the Renovate settings that silently stop pin updates, and opens ONE grouped PR per repository instead of twenty noisy ones.**

```bash
pinwatchbaran audit ~/repos/*
pinwatchbaran manifests ~/repos/*
pinwatchbaran renovate ~/repos/*
pinwatchbaran sync ~/repos/* --dry-run
pinwatchbaran pr ~/repos/app --branch chore/pin-sync --push
```

Python 3.8+ standard library only.

## The problem it solves

A pinned-by-SHA workflow is the only reproducible one, but teams drift: a Renovate preset with `updatePinnedDependencies: false` can leave 259 pinned references untouched for weeks while the bot looks healthy. And when the bot does work, twenty separate PRs drown the review queue. This tool makes the pins visible, resolves the real SHAs, and groups the update.

## What you get

- **`audit`** - classifies every `uses:` (and `docker://`) as `sha`, `tag`, `branch`, `latest` or `missing`, with file and line. Exit 1 when a mutable pin exists.
- **`manifests`** - `packageManager` without a `+sha` integrity, a moving `rust-toolchain` channel (`stable`/`beta`/`nightly`), and `Dockerfile` base images without a digest (or with `latest`).
- **`renovate`** - flags `updatePinnedDependencies: false`, `pinDigests: false`, `enabled: false`, `rangeStrategy: widen`, disabling presets in `extends`, and an unset `pinDigests` with a warning.
- **`sync`** - resolves every tag to a SHA through `git ls-remote` (cached in `.pinwatch-cache.json`), shows the proposed `tag -> SHA` rewrite, and writes it only with `--write`.
- **`pr`** - one branch, one commit, all rewrites grouped; `--push` pushes and opens the PR with `gh pr create` (dry run otherwise).
- **`--json`** on `audit`, `manifests` and `renovate`.

## Proof from this build

**19/19 unit tests pass** (`pytest tests -q`): `uses:` parsing (step, cache comment, docker tag, local action), pin classification (SHA, tag, branch, latest, missing, docker digest), workflow scanning and summary counts, `packageManager` in all four states, a moving vs exact Rust channel, Dockerfile `latest`/tagged/digest/scratch, every Renovate blind spot plus an unset `pinDigests` and invalid JSON, tag -> SHA resolution with a cache, the grouped plan with a fake remote, dry-run vs write, and the CLI exit codes.

## Requirements

Python 3.8+, `git` (for `ls-remote`), and `gh` only for `pr --push`.

## Honest scope

- It pins to the commit a tag points at **today**: a moved tag is detected next run, not prevented.
- `git ls-remote` needs network access; without it, `sync` finds nothing (the audit still works offline).
- The workflow parser is line-based by design (standard library only): a `uses:` split across lines is missed.
- The Renovate lint reads one config file per repository; a preset's internals are not fetched.
- `pr --push` writes to your repository: the dry run is the default.
- No credentials, no API key, no telemetry.

---

# العربية - pinwatchbaran

**الوسم مثل `actions/checkout@v4` قابل للتحرك. هذه الأداة تدقّق كل `uses:`، وتحوّل الوسوم إلى بصمات SHA عبر `git ls-remote` (بلا مفتاح API)، وتفحص بقية الإصدارات العائمة (`packageManager` · `rust-toolchain.toml` · صور `Dockerfile`)، وتكشف إعدادات Renovate التي توقف تحديث المثبّتات بصمت، وتفتح PR واحداً مجمّعاً لكل مستودع بدل عشرين PR مزعجاً.**

- **`audit`**: تصنيف كل `uses:` (و`docker://`) إلى `sha`/`tag`/`branch`/`latest`/`missing` مع الملف والسطر، وخروج 1 عند وجود تثبيت متحرك.
- **`manifests`**: `packageManager` بلا `+sha` · قناة Rust متحركة · صور أساس بلا digest أو بـ`latest`.
- **`renovate`**: `updatePinnedDependencies: false` · `pinDigests: false` · `enabled: false` · `rangeStrategy: widen` · presets معطّلة.
- **`sync`**: يحل الوسوم إلى SHA (مع كاش) ويعرض التعديل المقترح، ويكتب فقط مع `--write`.
- **`pr`**: فرع واحد والتزام واحد لكل التعديلات، و`--push` يرفع ويفتح الـPR عبر `gh` (تجربة جافة افتراضياً).
- **19/19 اختباراً ناجحاً** · Python 3.8+ والمكتبة المعيارية فقط.
- **النطاق بصدق:** التثبيت على SHA الحالي للوسم، فتحرك الوسم يُكتشف لاحقاً لا يُمنع؛ و`ls-remote` يحتاج شبكة؛ والمحلل سطري بطبيعته؛ و`pr --push` يكتب في مستودعك فالتجربة الجافة هي الافتراضي؛ بلا بيانات اعتماد ولا تتبع.

---

**License:** MIT © 2026 Baran Avisat - free to use, modify and redistribute with the copyright notice kept.
