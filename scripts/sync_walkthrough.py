#!/usr/bin/env python3
"""Refresh the command output blocks of docs/WALKTHROUGH.md from docs/evidence/walkthrough-outputs.txt.
A block line "$ docker exec ..." whose command also appears in the evidence file gets that run's output, so the
walkthrough never shows output from an older deploy. Blocks that are not in the evidence file are left alone."""
import pathlib, re, sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
evidence = (ROOT / "docs/evidence/walkthrough-outputs.txt").read_text()


def segments(text):
    """Split 'text' into (command line, output) pairs; a command line starts with '$ '."""
    out, cmd, body = [], None, []
    for line in text.split("\n"):
        if line.startswith("$ "):
            if cmd is not None:
                out.append((cmd, body))
            cmd, body = line, []
        elif cmd is not None:
            body.append(line)
    if cmd is not None:
        out.append((cmd, body))
    return out


fresh = {cmd: "\n".join(body).rstrip("\n") for cmd, body in segments(evidence)}
doc_path = ROOT / "docs/WALKTHROUGH.md"
doc = doc_path.read_text()
replaced = 0


def fix_block(m):
    global replaced
    lines = m.group(1).split("\n")
    result, i = [], 0
    while i < len(lines):
        line = lines[i]
        if line in fresh:
            j = i + 1
            while j < len(lines) and not lines[j].startswith("$ "):
                j += 1
            result += [line] + fresh[line].split("\n")
            if j < len(lines):
                result.append("")
            replaced += 1
            i = j
        else:
            result.append(line)
            i += 1
    return "```\n" + "\n".join(result).rstrip("\n") + "\n```"


new = re.sub(r"```\n(\$ docker exec.*?|\$ \(.*?)\n```", fix_block, doc, flags=re.S)
doc_path.write_text(new)
print(f"WALKTHROUGH.md: {replaced} command outputs refreshed from walkthrough-outputs.txt")
missing = [c for c in fresh if c not in new]
if missing:
    print("not shown in the walkthrough:", *missing, sep="\n  ")
