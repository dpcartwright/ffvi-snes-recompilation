#!/usr/bin/env python3
"""check-public.py: gate a tree before it is published.

It reports anything that must not appear in a public recompilation repository:

  * cartridge data and derived artefacts, by file type and path
    (ROM images, patches, saves, savestates, input movies, generated C trees);
  * any binary file that is not on the tree's allowlist;
  * long hex runs and byte-pair dumps that may be cartridge bytes;
  * personal and infrastructure details: absolute home paths, private and public
    IPv4 addresses, host:port pairs, e-mail addresses, ssh targets;
  * every needle in an optional private denylist (host names, domains, user
    names, internal repository paths). The denylist is never committed to a
    public tree, so pass it with --denylist or PUBLIC_DENYLIST.

Usage:
  check-public.py [--root DIR] [--denylist FILE] [--allow FILE] [--git] [--selftest]

  --root DIR      tree to scan (default: .)
  --git           scan only files git tracks under DIR (default: every file,
                  skipping .git/)
  --denylist FILE one needle per line (case-insensitive, matched on word
                  boundaries; '#' starts a comment; 're:' prefix = raw regex)
  --allow FILE    tree allowlist (default: DIR/.public-allow if present). Lines:
                    binary <glob>          allow a binary file (box art, icons)
                    path <glob>            allow a path rule hit (e.g. a test fixture)
                    hex <glob>             skip the hex-run check for files matching
                    leak <glob> <class>    skip one class for files matching
  Line-level escape: a line containing 'public-ok:' followed by a reason is
  never reported. Use it for a hash or an address you mean to publish, and give
  the reason.

Exit status: 0 = clean, 1 = findings, 2 = usage error.

This is a contributor tool, not a technical control. It only checks what it is
given, so run it on the tree you are about to publish.
"""

from __future__ import annotations

import argparse
import fnmatch
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

# ---------------------------------------------------------------- path rules
# (glob, reason). Matched against the repo-relative POSIX path, case-insensitive.
PATH_RULES: list[tuple[str, str]] = [
    ("*.sfc", "ROM image"), ("*.smc", "ROM image"), ("*.swc", "ROM image"),
    ("*.fig", "ROM image"), ("*.gba", "ROM image"), ("*.gb", "ROM image"),
    ("*.gbc", "ROM image"), ("*.nes", "ROM image"), ("*.bin", "raw binary/firmware"),
    ("*.rom", "ROM image"), ("*.zip", "archive (may hold a ROM)"),
    ("*.7z", "archive (may hold a ROM)"), ("*.ips", "ROM patch"), ("*.bps", "ROM patch"),
    ("*.ups", "ROM patch"), ("*.xdelta", "ROM patch"), ("*.srm", "save RAM"),
    ("*.sav", "save RAM"), ("*.state", "savestate"), ("*.st[0-9]", "savestate"),
    ("*.ss[0-9]", "savestate"), ("*.bst", "savestate"), ("*.bk2", "input movie"),
    ("*.bkm", "input movie"), ("*.smv", "input movie"), ("*.lsmv", "input movie"),
    ("*.bsv", "input movie"), ("*.fm2", "input movie"), ("*.vbm", "input movie"),
    ("*.wav", "audio (likely captured from the game)"),
    ("*.spc", "SPC music dump"), ("*.vgm", "music dump"),
    ("*/gen/*", "generated C tree"), ("*/gen-*/*", "generated C tree"),
    ("*/src/gen*/*", "generated C tree"), ("vanilla/*", "ROM working directory"),
    ("rom/*", "ROM intake directory"), ("roms/*", "ROM directory"),
    ("sessions/*", "recorded play sessions"), ("*/sessions/*", "recorded play sessions"),
    ("*.wram", "memory dump"), ("*.vram", "memory dump"), ("*.dump", "memory dump"),
]
# These names may appear anywhere: a README explaining what goes in rom/ is fine.
PATH_RULE_EXEMPT = ("README.md", ".gitkeep", ".gitignore")

# ---------------------------------------------------------------- line rules
IP4 = r"(?<![0-9.])(?:\d{1,3}\.){3}\d{1,3}(?![0-9.])"
LEAK_CLASSES: list[tuple[str, re.Pattern[str]]] = [
    ("abs-path", re.compile(
        r"(/home/[A-Za-z0-9._-]+|/root/[A-Za-z0-9._-]+|/Users/[A-Za-z0-9._-]+"
        r"|/mnt/[a-z]/Users|[A-Za-z]:\\\\?Users\\\\?[A-Za-z0-9._-]+|/srv/[A-Za-z0-9._-]+"
        r"|/opt/[A-Za-z0-9._-]+/|~/[A-Za-z0-9._-]+-projects)")),
    ("ip4", re.compile(IP4)),
    ("host-port", re.compile(r"(?<![\w.-])(?:localhost|[a-z0-9-]+(?:\.[a-z0-9-]+)+):\d{2,5}\b", re.I)),
    ("email", re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")),
    ("ssh-target", re.compile(r"\b(?:ssh|scp|rsync)\b[^\n]*?\b[a-z_][a-z0-9_-]*@[A-Za-z0-9.-]+")),
    ("secret-ish", re.compile(r"(?i)(private-token|authorization:\s*bearer|api[_-]?key\s*[=:]\s*\S{8,}|glpat-|ghp_)")),  # public-ok: gate pattern
]
# IPs that are documentation or loopback values, never infrastructure.
IP_OK = {"127.0.0.1", "0.0.0.0", "255.255.255.255"}
# Version-like dotted quads (1.2.3.4) are common in prose; only flag ones that
# look like addresses: first octet in a private/public routable range and every
# octet <= 255.
def _ip_is_address(s: str) -> bool:
    parts = [int(p) for p in s.split(".")]
    if any(p > 255 for p in parts) or s in IP_OK:
        return False
    return parts[0] >= 10  # 1.2.3.4-style version strings start low

EMAIL_OK = re.compile(r"(?i)(noreply@anthropic\.com|@example\.(com|org)|@users\.noreply\.github\.com"
                      r"|git@github\.com|git@gitlab\.com)")
HOSTPORT_OK = re.compile(r"(?i)^(localhost|127\.0\.0\.1|0\.0\.0\.0|example\.(com|org)):")

# Hex: a run of >=33 contiguous hex digits that is not an md5/sha1/sha256 sized
# token, or >=12 space-separated byte pairs. Both are what a cartridge dump looks
# like; hashes are what a provenance line looks like.
HEX_RUN = re.compile(r"(?<![0-9A-Fa-f])[0-9A-Fa-f]{33,}(?![0-9A-Fa-f])")
HASH_LENGTHS = {40, 64, 128}
BYTE_PAIRS = re.compile(r"(?<![0-9A-Fa-f])(?:[0-9A-Fa-f]{2}[ ,]+(?:0x)?){11,}[0-9A-Fa-f]{2}(?![0-9A-Fa-f])")
OK_MARK = "public-ok:"

TEXT_SNIFF = 8192


def is_binary(p: Path) -> bool:
    try:
        chunk = p.open("rb").read(TEXT_SNIFF)
    except OSError:
        return False
    if b"\0" in chunk:
        return True
    try:
        chunk.decode("utf-8")
    except UnicodeDecodeError as e:
        # A multi-byte char cut by the sniff boundary is still text.
        return e.start < len(chunk) - 4
    return False


def load_allow(path: Path | None) -> dict[str, list]:
    allow: dict[str, list] = {"binary": [], "path": [], "hex": [], "leak": []}
    if not path or not path.is_file():
        return allow
    for raw in path.read_text().splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        kind, _, rest = line.partition(" ")
        rest = rest.strip()
        if kind not in allow or not rest:
            raise SystemExit(f"check-public: bad allow line: {raw!r}")
        if kind == "leak":
            glob, _, cls = rest.partition(" ")
            allow["leak"].append((glob, cls.strip()))
        else:
            allow[kind].append(rest)
    return allow


def load_denylist(path: Path | None) -> list[tuple[str, re.Pattern[str]]]:
    out = []
    if not path:
        return out
    if not path.is_file():
        raise SystemExit(f"check-public: denylist {path} not found")
    for raw in path.read_text().splitlines():
        line = raw.split("#", 1)[0].strip() if not raw.lstrip().startswith("re:") else raw.strip()
        if not line:
            continue
        if line.startswith("re:"):
            out.append((line, re.compile(line[3:], re.I)))
        else:
            out.append((line, re.compile(r"(?<![A-Za-z0-9])" + re.escape(line) + r"(?![A-Za-z0-9])", re.I)))
    return out


def match_any(rel: str, globs) -> bool:
    low = rel.lower()
    return any(fnmatch.fnmatch(low, g.lower()) for g in globs)


def list_files(root: Path, use_git: bool) -> list[str]:
    if use_git:
        out = subprocess.run(["git", "-C", str(root), "ls-files", "-z"], capture_output=True, check=True).stdout
        return [f for f in out.decode().split("\0") if f]
    files = []
    for dp, dns, fns in os.walk(root):
        dns[:] = [d for d in dns if d != ".git"]
        for fn in fns:
            files.append(str((Path(dp) / fn).relative_to(root).as_posix()))
    return sorted(files)


def scan(root: Path, denylist, allow, use_git: bool) -> list[str]:
    findings: list[str] = []
    for rel in list_files(root, use_git):
        p = root / rel
        if p.is_symlink():
            tgt = os.readlink(p)
            if tgt.startswith("/") or ".." in Path(tgt).parts and not (p.parent / tgt).resolve().is_relative_to(root.resolve()):
                findings.append(f"{rel}: symlink leaves the tree -> {tgt}")
            continue
        if not p.is_file():
            continue
        base = rel.rsplit("/", 1)[-1]
        if base not in PATH_RULE_EXEMPT and not match_any(rel, allow["path"]):
            for glob, why in PATH_RULES:
                if fnmatch.fnmatch(rel.lower(), glob) or fnmatch.fnmatch("/" + rel.lower(), glob):
                    findings.append(f"{rel}: path rule '{glob}' ({why})")
                    break
        if is_binary(p):
            if not match_any(rel, allow["binary"]):
                findings.append(f"{rel}: binary file not on the allowlist")
            continue
        try:
            text = p.read_text(encoding="utf-8", errors="replace")
        except OSError as e:
            findings.append(f"{rel}: unreadable ({e})")
            continue
        skip_hex = match_any(rel, allow["hex"])
        skip_cls = {cls for g, cls in allow["leak"] if fnmatch.fnmatch(rel.lower(), g.lower())}
        for n, line in enumerate(text.splitlines(), 1):
            if OK_MARK in line:
                continue
            short = line.strip()[:160]
            for cls, rx in LEAK_CLASSES:
                if cls in skip_cls:
                    continue
                for m in rx.finditer(line):
                    s = m.group(0)
                    if cls == "ip4" and not _ip_is_address(s):
                        continue
                    if cls == "email" and EMAIL_OK.search(s):
                        continue
                    if cls == "host-port" and HOSTPORT_OK.match(s):
                        continue
                    findings.append(f"{rel}:{n}: {cls}: {short}")
                    break
            for needle, rx in denylist:
                if rx.search(line):
                    findings.append(f"{rel}:{n}: denylist[{needle}]: {short}")
                    break
            if not skip_hex:
                for m in HEX_RUN.finditer(line):
                    if len(m.group(0)) not in HASH_LENGTHS:
                        findings.append(f"{rel}:{n}: hex-run({len(m.group(0))}): {short}")
                        break
                if BYTE_PAIRS.search(line):
                    findings.append(f"{rel}:{n}: byte-pairs: {short}")
    return findings


def selftest() -> int:
    cases = {
        "ok/README.md": "Build with cmake. sha256 " + "a" * 64 + "\nversion 1.2.3.4\n",
        "ok/port.c": "connect to 127.0.0.1:8080 and localhost:5000\n",
        "bad/rom/game.sfc": "x",
        "bad/notes.md": "copied from /home/someone/tree\n",  # public-ok: selftest fixture
        "bad/ip.md": "server at 10.1.2.3\n",  # public-ok: selftest fixture
        "bad/dump.md": "bytes: 48 0A AA A9 C2 85 12 C2 20 BF BB E0 C2 85\n",  # public-ok: selftest fixture
        "bad/run.md": "deadbeef" * 6 + "\n",  # public-ok: selftest fixture
        "bad/host.md": "deploy to buildbox.internal:8443\n",  # public-ok: selftest fixture
        "bad/deny.md": "run it on frobnitz-box\n",  # public-ok: selftest fixture
        "ok/marked.md": "address 10.0.0.1 public-ok: documentation example\n",
    }
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        for rel, body in cases.items():
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            (root / rel).write_text(body)
        (root / "bad/blob.dat").write_bytes(b"\0\1\2")
        deny = root / "deny.txt"
        deny.write_text("frobnitz-box\n")
        allow = load_allow(None)
        found = scan(root, load_denylist(deny), allow, False)
    hit = lambda pfx: any(f.startswith(pfx) for f in found)
    want_bad = ["bad/rom/game.sfc", "bad/notes.md", "bad/ip.md", "bad/dump.md", "bad/run.md",
                "bad/host.md", "bad/deny.md", "bad/blob.dat"]
    errs = [f"missed {b}" for b in want_bad if not hit(b)]
    errs += [f"false positive: {f}" for f in found if f.startswith("ok/")]
    for e in errs:
        print("selftest FAIL:", e)
    print("selftest", "ok" if not errs else "FAILED", f"({len(found)} findings on the fixture)")
    return 0 if not errs else 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--root", default=".")
    ap.add_argument("--denylist", default=os.environ.get("PUBLIC_DENYLIST"))
    ap.add_argument("--allow")
    ap.add_argument("--git", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    root = Path(a.root)
    if not root.is_dir():
        print(f"check-public: {root} is not a directory", file=sys.stderr)
        return 2
    allow = load_allow(Path(a.allow) if a.allow else root / ".public-allow")
    denylist = load_denylist(Path(a.denylist) if a.denylist else None)
    found = scan(root, denylist, allow, a.git)
    for f in found:
        print(f)
    files = len(list_files(root, a.git))
    tag = "with" if denylist else "WITHOUT"
    print(f"check-public: {len(found)} finding(s) in {files} file(s), {tag} a private denylist", file=sys.stderr)
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
