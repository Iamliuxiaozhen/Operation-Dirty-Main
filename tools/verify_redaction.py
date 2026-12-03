#!/usr/bin/env python3
"""Assert that a redacted artefact contains none of the identifiers it must not.

    python3 tools/verify_redaction.py evidence/*.txt evidence/*.jsonl

Exits non-zero and lists the offending line numbers if any forbidden token is
found, so this can run in CI before publication. The token list is deliberately
independent of `tools/build_evidence.py`: if someone edits the redaction table and
gets an ordering rule wrong, this still catches the leak.
"""
import re
import sys

# Tokens that must never appear in a published artefact. Case-insensitive.
#
# Also listed are prefixes, not just whole words: truncation can cut a token in
# half (`.../zitzhen/x` -> `.../zitzh`), and a half token would otherwise pass.
FORBIDDEN = [
    # account / human identities
    r"olive", r"liuxiaoz", r"zitzh", r"iamliuxiaozhen", r"\blin\b",
    # repository and sibling projects
    r"\bzgs", r"kzhent", r"zhento", r"zgs-software",
    # first-party package names
    r"patchspl", r"gittun", r"\bwin12", r"ddm-sy", r"calamar", r"installer-promp",
    # branding and infrastructure
    r"zit studio", r"3b310141",
    # internal host details
    r"hyperworkbuddy", r"7\.0\.0-44", r"e371f3d8", r"363535165",
    # real endpoints
    r"apt\.[a-z0-9.-]+\.cn",
]
FORBIDDEN = [(p, re.compile(p, re.IGNORECASE)) for p in FORBIDDEN]

bad = 0
for path in sys.argv[1:]:
    with open(path, encoding="utf-8") as fh:
        for lineno, line in enumerate(fh, 1):
            for pattern, rx in FORBIDDEN:
                for match in rx.finditer(line):
                    ctx = line[max(0, match.start() - 40): match.end() + 40]
                    print(f"{path}:{lineno}: {pattern} -> …{ctx.strip()}…")
                    bad += 1

if bad:
    print(f"\nFAIL: {bad} forbidden token occurrence(s)", file=sys.stderr)
    sys.exit(1)

print(f"OK: no forbidden token in {len(sys.argv) - 1} file(s)")
