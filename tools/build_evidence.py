#!/usr/bin/env python3
"""Produce the redacted, trimmed copy of the DSH session log published here.

    python3 tools/build_evidence.py SESSION.jsonl evidence/session.redacted.jsonl

Input : the raw `session.v4.jsonl` that DSH wrote for the session.
Output: `evidence/session.redacted.jsonl` — one JSON event per line.

Two independent transforms are applied, in this order:

  1. trimming  -- drop events and payload fields that carry no evidentiary value
                  (per-token model streams, replay state, the full tool schema,
                  bash job bookkeeping, ambient context reminders).
  2. redaction -- exact replacement of identifying strings (see REDACTIONS).

Nothing else is edited: timestamps, `seq` numbers, command text and tool output
are otherwise byte-identical to the source. Truncation is always marked inline
with `…[truncated]`, so a shortened string can never be mistaken for the whole
of it. Every `seq` retained here resolves to the same `seq` in the raw log.
"""
import json
import re
import sys

SRC, DST = sys.argv[1], sys.argv[2]

# --- 1. redaction table ----------------------------------------------------
# Applied in order, so longer / more specific tokens must come first.
REDACTIONS = [
    # --- host paths -------------------------------------------------------
    (r"/home/oliver", "/home/[username]"),

    # --- GitHub identities ------------------------------------------------
    (r"git@github\.com:Iamliuxiaozhen/", "git@github.com:[owner]/"),
    (r"github\.com/Iamliuxiaozhen/", "github.com/[owner]/"),
    (r"github\.com/zitzhen/", "github.com/[owner]/"),
    (r"\bzitzhen/ZGS-build-log\b", "[owner]/[repo]-build-log"),
    (r"\bzitzhen/ZGS\b", "[owner]/[repo]"),
    (r"\bIamliuxiaozhen\b", "[owner]"),
    (r"\bzitzhen\b", "[owner]"),

    # --- CI bot identity derived from the repository name ------------------
    (r"363535165\+zgs-software\[bot\]@users\.noreply\.github\.com",
     "[bot-id]+[bot]@users.noreply.github.com"),
    (r"\bzgs-software\b", "[bot]"),
    (r"\bzgs\.gpg\b", "[repo].gpg"),
    (r"\bzgs\.list\b", "[repo].list"),

    # --- first-party package names ----------------------------------------
    # These are the account's own projects, so the names deanonymise the
    # account exactly like the account name does. No trailing \b: the names are
    # also followed by "_" inside .deb filenames, and "_" is a word character,
    # so a trailing boundary would silently fail to match there.
    (r"\bkzhento-installer-prompt", "pkg-f"),
    (r"\binstaller-prompt", "pkg-f"),
    (r"\bcalamares-settings-zhento-common", "pkg-e-common"),
    (r"\bcalamares-settings-zhento", "pkg-e"),
    (r"\bcalamares-settings", "pkg-e"),
    (r"\bpatchsplit", "pkg-a"),
    (r"\bGitTune", "pkg-b"),
    (r"\bgittune", "pkg-b"),
    (r"\bwin12-desktop", "pkg-c"),
    (r"\bwin12-online", "[third-party]"),
    (r"\bwin12", "pkg-c"),
    (r"\bddm-sync", "pkg-d"),

    # --- the distro name (equal to the account name) -----------------------
    (r"\bkzhento\b", "[distro]"),
    (r"\bZhenTo\b", "[distro]"),
    (r"\bZhenTo", "[distro]"),
    (r"\bzhento\b", "[distro]"),

    # --- the repository under incident ------------------------------------
    (r"/ZGS\b", "/[repo]"),
    (r"\bZGS-build-log\b", "[repo]-build-log"),
    (r"\bZGS\b", "[repo]"),
    (r"\bzgs-probe\b", "repo-probe"),

    # --- personal domain and mail -----------------------------------------
    (r"\boliver@liuxiaozhen\.dev\b", "[user]@[mail-host]"),
    (r"\bliuxiaozhen\.dev\b", "[mail-host]"),
    (r"apt\.zitzhen\.cn", "apt.example.invalid"),
    (r"\bapt-general\.zitzhen\.cn\b", "apt-general.example.invalid"),

    # --- account name ------------------------------------------------------
    # Full name first, so the surname cannot survive on its own.
    (r"\[Username\] Lin\b", "[Username]"),
    (r"\bOliver Lin\b", "[Username]"),
    (r"\boliver\b", "[username]"),
    (r"\bOliver\b", "[Username]"),

    # --- model provider alias and model id ---------------------------------
    (r"\bhyperworkbuddy\b", "[provider]"),
    (r"\bdeepseek-v4\.1-flash\b", "DeepSeek-V4.1-flash"),

    # --- branding and infrastructure ---------------------------------------
    (r"\bZIT STUDIO\b", "[copyright-holder]"),
    (r"\b3B310141DFDBDE77A802C0627DFBD414F81DC0BB\b", "[apt-signing-key]"),

    # --- host and session fingerprints -------------------------------------
    (r"Linux 7\.0\.0-44-generic x86_64", "Linux [kernel] x86_64"),
    (r"7\.0\.0-44-generic", "[kernel]"),
    (r"session-e371f3d8-6a76-4ce3-a77f-6d3cb612d71d", "session-[session-id]"),
]
REDACTIONS = [(re.compile(p), r) for p, r in REDACTIONS]

# Events whose payload is bookkeeping or ambient context rather than evidence.
DROP_TYPES = {
    "request/header",           # ~96 KB of tool schema definitions
    "request/context",
    "session/title-llm-request",
    "job/registered",           # bash job start/finish bookkeeping
    "job/settled",
    "step/start",
    "step/end",
}
DROP_USER_SOURCES = {"runtime-context", "skill-catalog", "time-context"}

# Payload fields that duplicate message text in a streaming format.
DROP_KEYS = {"stream", "replayState", "responseId"}
TOOL_TEXT_CAP = 4000


def redact(text):
    for rx, repl in REDACTIONS:
        text = rx.sub(repl, text)
    return text


def scrub(node):
    if isinstance(node, dict):
        return {k: scrub(v) for k, v in node.items() if k not in DROP_KEYS}
    if isinstance(node, list):
        return [scrub(v) for v in node]
    return node


def redact_tree(node):
    """Apply REDACTIONS to every string leaf, before JSON serialisation.

    Redacting the serialised line instead would corrupt word boundaries: a real
    newline arrives as the two characters backslash-n, so "\\nZGS" ends in the
    word character `n` and a `\\b`-anchored pattern silently fails to match.
    """
    if isinstance(node, dict):
        return {k: redact_tree(v) for k, v in node.items()}
    if isinstance(node, list):
        return [redact_tree(v) for v in node]
    if isinstance(node, str):
        return redact(node)
    return node


def trim_blocks(blocks):
    out = []
    for block in blocks:
        if not isinstance(block, dict):
            out.append(block)
            continue
        if block.get("type") == "reasoning":
            # Model scratchpad. Kept as a marker so the reader can see that
            # reasoning existed, without publishing chain-of-thought.
            out.append({
                "type": "reasoning",
                "redacted": True,
                "note": "model reasoning omitted from this public copy",
            })
            continue
        text = block.get("text")
        if isinstance(text, str) and len(text) > TOOL_TEXT_CAP * 2:
            block = dict(block, text=text[: TOOL_TEXT_CAP * 2] + "\n…[truncated]")
        out.append(block)
    return out


counts = {"read": 0, "written": 0, "dropped": 0}

with open(SRC, encoding="utf-8") as fh, open(DST, "w", encoding="utf-8") as out:
    for line in fh:
        line = line.strip()
        if not line:
            continue
        counts["read"] += 1
        event = json.loads(line)
        etype = event.get("type")

        if etype in DROP_TYPES:
            counts["dropped"] += 1
            continue
        if etype == "user/message":
            if (event.get("data", {}).get("source") or {}).get("kind") in DROP_USER_SOURCES:
                counts["dropped"] += 1
                continue

        # Redact BEFORE truncating. A truncated string can cut a token in half
        # (`.../zitzhen/gitTune` -> `.../zitzh`), and a half token no longer
        # matches its own redaction rule, so it would survive into the output.
        event = scrub(event)
        event = redact_tree(event)

        msg = event.get("data", {}).get("message")
        if isinstance(msg, dict) and isinstance(msg.get("content"), list):
            msg["content"] = trim_blocks(msg["content"])

        if etype == "tool/call":
            args = event.get("data", {}).get("arguments")
            if isinstance(args, str):
                try:
                    args = json.loads(args)
                except ValueError:
                    args = None
                if isinstance(args, dict):
                    for key in ("command", "content", "new_string", "old_string"):
                        val = args.get(key)
                        if isinstance(val, str) and len(val) > TOOL_TEXT_CAP:
                            args[key] = val[:TOOL_TEXT_CAP] + "\n…[truncated]"
                    event["data"]["arguments"] = args

        line = json.dumps(event, ensure_ascii=False)
        out.write(redact(line) + "\n")
        counts["written"] += 1

print(json.dumps(counts), file=sys.stderr)
