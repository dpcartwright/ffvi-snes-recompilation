#!/usr/bin/env python3
"""Prove callee exit widths from the callee's own code, for callees no caller continuation reveals.

  prove_exit_widths.py <authority.json|dispatch.json> <cfg-overlay-dir> [--check]

(The dispatch authority adds the pointer-table call targets: the battle main loop's command table
at $C2:13FE.)

tools/infer_exit_widths.py learns a callee's exit widths from what its callers do after the call
(sized immediates on the straight line from the return address). A call followed by another call or
by RTS reveals nothing, the callee keeps no exit fact, and the analysis cannot decode the caller's
continuation (`truncated_call_continuation`): the whole caller variant is LLE-only. 2026-12-04:
CheckEntrances ($C0:18A3) calls $C0:18E4 then $C0:1A77 then returns; both callees set M with
REP/SEP on every path, so their exit widths are fixed by their own code.

Here each callee is walked forward from its entry once per entry width pair (m, x), carrying the
widths: REP/SEP set them; every path is followed (branches, BRA/BRL, JMP abs within the bank); a
JSR/JSL continues with the nested callee's proven exit widths for the widths at that call. At every
RTS/RTL the widths are recorded, if the stack is back at the entry depth (pushes and pulls are
counted at the walk's widths): a return at another depth goes to some other frame (a shared tail
that drops the return address: $C0:1A26), and refuses the proof. A callee gets `exit_mx_variant <t> <em> <ex> <xm> <xx>` only for an
entry pair whose walk reached at least one return, every return agrees, and nothing unprovable is
reachable: PLP, RTI, XCE, BRK/COP/STP/WAI, indirect jumps or calls, JML, a nested callee with no
proof, an instruction missing from the authority, or a return-address manipulation the walk cannot
see (PLA/PLX/PLY/PLB/PLD/PHK... are fine, but a stack-relative store to the return slot is not
modelled, so callees that rewrite S with TCS/TXS are refused). Facts are added only for callees the
overlay has no exit fact for (exit_mx_at / exit_mx_variant / exit_mx_set), or whose existing facts
the callee's code contradicts: those fact lines are commented out (reported) and replaced by the
proven variants. 2026-12-04: the lane survey's `exit_mx_variant c202dc 1 1 0 0` (a worker missed
the SEP #$20 before the RTS) made the battle main loop continue with 16-bit A after JSR $02DC,
an authority conflict at $C2:0100 that left the whole Battle_ext variant LLE-only. A PLP is
followed only when it pulls a P byte the walk itself pushed with PHP (the widths are restored).
Pointer-table sites listed in the dispatch authority are followed (2026-12-04): a JSR (abs,X)
`ptrcall` continues with the widths every handler's proof agrees on (unknown otherwise, as for an
unprovable callee); a JMP (abs,X) `ptrtail` continues into every handler in the same frame. Such
sites not in the dispatch authority still refuse. The menu's $C2:2701 handler call was the root
blocker of 71 LLE-only caller variants. An RTS whose return word this walk pushed with PEA
is a jump to that word + 1 (the battle command handlers end `PEA $317A; RTS`: every handler of
the $C2:13FE table did, so Battle_ext's main loop stayed LLE-only). Callee cleanup (2026-12-04):
CheckStatus ($C2:5864) takes 4 bytes the caller PEA'd and ends `LDA 1,S; STA 5,S; PLA; PLA; RTS`,
moving its return word over the arguments. The walk tracks where the return word is: an `LDA n,S`
(16-bit A) that loads it, immediately followed by `STA k,S`, moves it k-n bytes up; any other
stack-relative store that overlaps it refuses. The RTS must then be exactly at that word, and the
proof carries the bytes the callee removed from its caller's stack; a caller's walk drops them at the
call's continuation. Every $C2:13FE handler calls CheckStatus, so the main loop stayed LLE-only.
Recursion (2026-12-10): a callee that reaches itself again (the battle's $C2:1554, through the
$C2:155D ptrtail and the rage handler $C2:1560) is proven by fixed point: each candidate exit is
assumed for the recursive call and accepted only if the walk then proves exactly that exit
(exit_widths_fixed). Those three callees kept the battle main loop $C2:0000 LLE-only. The whole
pass repeats until nothing new is proven (settle): a caller walked before its recursive callee's
fixed point would otherwise keep the callee's unknown exit.
Non-local exits (2026-12-10): a path that pulls exactly its return word (never more) and then jumps
away (JMP/JML/BRA/BRL) never comes back to the caller's continuation; it adds no exit, provided the
callee's real returns use a return word of that size. CheckBattleEnd ($C2:47ED) ends a battle with
`PLA PLA JMP TerminateBattle` and CheckFinalBattle ($C2:4A76) with `PLA PLA BRA BattleEnd_06`; it
was the last unproven callee of the battle main loop.
Several exit widths (2026-12-11): a walk whose returns all agree on the stack but not on the widths
used to prove nothing. It now gives `exit_mx_set <t> M<m>X<x> <exits>` (the callee returns in one of
those widths). FF III's DoTargetEffect ($C2:387E) calls `JSR (TargetEffectTbl,X)`; 12 of its
handlers ($C2:3AC5 ...) return with A 8 or 16 bits, and the PLP after the call makes either fine,
but with no exit fact the recompiler kept DoTargetEffect LLE-only at every width. A caller's own
walk still treats such a callee's differing width as unknown.
--check: report what would be proven and contradicted, and write nothing.
"""
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

BRANCH = {0x10, 0x30, 0x50, 0x70, 0x90, 0xB0, 0xD0, 0xF0}
RET = {0x60, 0x6B}
# Unprovable: RTI, XCE, BRK, COP, STP, WAI, JMP (abs) / (abs,X) / [abs], JML long, JSR (abs,X),
# TCS, TXS (S rewritten: the return the walk sees may not be the one taken).
REFUSE = {0x40, 0xFB, 0x00, 0x02, 0xDB, 0xCB, 0x6C, 0x7C, 0xDC, 0x5C, 0xFC, 0x1B, 0x9A}  # public-ok: 65816 refused-opcode set
FACT = re.compile(r"^\s*(exit_mx_at|exit_mx_variant|exit_mx_set)\s+([0-9a-fA-F]+)\b(.*)$")


def rel(pc, nxt, b):
    bank = pc & 0xFF0000
    if len(b) == 2:
        return bank | ((nxt + (b[1] - 256 if b[1] & 0x80 else b[1])) & 0xFFFF)
    return bank | ((nxt + int.from_bytes(b[1:3], "little", signed=True)) & 0xFFFF)


def insn_len_ok(b, m, x):
    """The authority's length for this instruction must match the walk's widths, or the walk is
    reading code assembled for other widths (it then refuses)."""
    op = b[0]
    if op in {0x09, 0x29, 0x49, 0x69, 0x89, 0xA9, 0xC9, 0xE9}:
        return m is not None and len(b) == (2 if m else 3)
    if op in {0xA0, 0xA2, 0xC0, 0xE0}:
        return x is not None and len(b) == (2 if x else 3)
    return True


def push_bytes(op, m, x):
    """Bytes this instruction pushes (+) or pulls (-) at the given widths (None: width unknown)."""
    if op in (0x48, 0x68) and m is None: return None
    if op in (0xDA, 0x5A, 0xFA, 0x7A) and x is None: return None
    if op == 0x48: return 1 if m else 2        # PHA
    if op in (0xDA, 0x5A): return 1 if x else 2  # PHX, PHY
    if op == 0x68: return -(1 if m else 2)     # PLA
    if op in (0xFA, 0x7A): return -(1 if x else 2)
    if op in (0x8B, 0x4B, 0x08): return 1      # PHB, PHK, PHP
    if op in (0xAB, 0x28): return -1           # PLB, PLP
    if op in (0x0B, 0xF4, 0xD4, 0x62): return 2  # PHD, PEA, PEI, PER
    if op == 0x2B: return -2                   # PLD
    return 0


class Prover:
    def __init__(self, insns, limit=20000, dispatches=()):
        self.insns = insns
        # pointer-table sites from the dispatch authority: JSR (abs,X) `ptrcall` and JMP (abs,X)
        # `ptrtail` -> every listed target (the walk follows all of them)
        self.tables = {int(dsp["site_pc24"], 16): (dsp["kind"], [int(t, 16) for t in dsp["targets"]
                                                                 if int(t, 16) & 0xFFFF])
                       for dsp in dispatches if dsp.get("kind") in ("ptrcall", "ptrtail")}
        self.memo = {}          # (entry, m, x) -> (m, x, bytes the callee drops from its caller) | None
        self.active = set()
        self.limit = limit
        self.assume = {}        # (entry, m, x) -> the exit a recursive call is assumed to have
        self.recursed = set()   # keys a walk met again while still walking them
        self.exit_sets = {}     # (entry, m, x) -> {(m, x), ...} of a completed walk whose returns differ

    def exit_widths(self, entry, m, x):
        key = (entry, m, x)
        if key in self.memo:
            return self.memo[key]
        if key in self.active:      # recursion: provable only under an assumption (exit_widths_fixed)
            self.recursed.add(key)
            return self.assume.get(key)
        self.active.add(key)
        res = self._walk(entry, m, x)
        self.active.discard(key)
        self.memo[key] = res
        return res

    def exit_widths_fixed(self, entry, m, x):
        """exit_widths, and for a callee that calls itself (directly or through a pointer table),
        the fixed point: assume each recursive call exits with candidate widths (m, x, 0 bytes
        dropped) and accept the candidate only if the whole walk then proves exactly it. Sound for
        every terminating run by induction on recursion depth: the deepest activation takes no
        recursive call, so its returns are among the walk's, which all equal the candidate. A
        rejected candidate's memo entries are discarded; with no candidate accepted the plain (possibly
        partial) result stands."""
        key = (entry, m, x)
        res = self.exit_widths(entry, m, x)
        full = lambda r: r is not None and None not in r[:2]
        if full(res) or key not in self.recursed:
            return res
        for cand in ((mm, xx, 0) for mm in (0, 1) for xx in (0, 1)):
            saved = dict(self.memo)
            # results left incomplete by the unknown recursive exit are walked again
            self.memo = {k: v for k, v in self.memo.items() if full(v)}
            self.assume[key] = cand
            got = self.exit_widths(entry, m, x)
            del self.assume[key]
            if got == cand:
                return got
            self.memo = saved
        return res

    def settle(self, targets):
        """Prove every target at every entry pair, then again with only the complete proofs kept,
        until a pass proves nothing new. One pass is order-dependent: a caller walked before a
        recursive callee's fixed point (exit_widths_fixed) sees that callee unproven ($C2:13D3,
        whose `JSR ($19C7,X)` handlers include $C2:1560 and $C2:1976, sorts before $C2:1554)."""
        full = lambda r: r is not None and None not in r[:2]
        n = -1
        while True:
            for t in targets:
                for m in (0, 1):
                    for x in (0, 1):
                        self.exit_widths_fixed(t, m, x)
            self.memo = {k: v for k, v in self.memo.items() if full(v)}
            if len(self.memo) == n:
                return
            n = len(self.memo)

    def _walk(self, entry, m0, x0):
        exits = set()
        seen = set()
        # pc, m, x, bytes pushed since entry, values this walk pushed whose content it knows:
        # ((depth, size, payload), ...): a PHP byte ("P", m, x) or a PEA word ("W", value); ro: how
        # many bytes above its entry position the return word now sits; ar: A holds the return word
        # (set by `LDA n,S`, good for the next instruction only); cm: which of the 3 bytes from the
        # return word up this walk overwrote (bit k: offset ro+1+k), judged at the return: an RTS owns
        # 2 of them, an RTL 3; low: the lowest depth this path has reached
        kinds = set()       # return word sizes of the real returns (RTS 2, RTL 3)
        nonlocal_ = set()   # the same for paths that pulled the return word and jumped away
        work = [(entry, m0, x0, 0, (), 0, False, 0, 0)]
        while work:
            if len(seen) > self.limit:
                return None
            st = work.pop()
            if st in seen:
                continue
            seen.add(st)
            pc, m, x, d, saved, ro, ar, cm, low = st
            if abs(d) > 64:
                return None
            b = self.insns.get(pc)
            if b is None or not insn_len_ok(b, m, x):
                return None
            op, nxt = b[0], pc + len(b)
            if op == 0xA3 and m == 0 and b[1] == d + ro + 1:
                work.append((nxt, m, x, d, saved, ro, True, cm, low))   # LDA n,S: the return word
                continue
            if op == 0x83:                                          # STA n,S
                lo = b[1] - d                                       # offset from the entry S
                if ar:
                    work.append((nxt, m, x, d, saved, lo - 1, False, 0, low))   # return word moved
                    continue
                for o in range(lo, lo + (1 if m == 1 else 2)):
                    if ro + 1 <= o <= ro + 3:
                        cm |= 1 << (o - ro - 1)
            table = self.tables.get(pc)
            if op == 0xFC and table and table[0] == "ptrcall":
                # every handler is a callee returning here: widths known only where all agree
                exs = [self.exit_widths(t, m, x) for t in table[1]]
                c = 0
                if any(e is None for e in exs):
                    em = ex_ = None
                else:
                    ms, xs, cs = {e[0] for e in exs}, {e[1] for e in exs}, {e[2] for e in exs}
                    em = ms.pop() if len(ms) == 1 else None
                    ex_ = xs.pop() if len(xs) == 1 else None
                    if len(cs) != 1:
                        return None         # handlers drop different amounts: depth unknown
                    c = cs.pop()
                work.append((nxt, em, ex_, d - c, tuple(r for r in saved if r[0] + r[1] <= d - c), ro, False, cm, low))
                continue
            if op == 0x7C and table and table[0] == "ptrtail":
                for t in table[1]:          # a tail into each handler, same frame
                    work.append((t, m, x, d, saved, ro, False, cm, low))
                continue
            if op in (0x4C, 0x5C, 0x80, 0x82) and not ro and d == low and d in (-2, -3):
                # Non-local exit: the path pulled exactly the return word (and never more) and
                # jumps away (CheckBattleEnd, $C2:47ED: `PLA PLA JMP TerminateBattle`;
                # CheckFinalBattle, $C2:4A76: `PLA PLA BRA BattleEnd_06`). It never
                # comes back to the caller's continuation, so it adds no exit; the call's real
                # returns must use a return word of the same size.
                nonlocal_.add(-d)
                continue
            if op in REFUSE:
                return None
            if op == 0x60 and ro:
                if d != -ro or cm & 0b011:
                    return None             # not at the moved return word, or it was overwritten
                exits.add((m, x, ro))
                kinds.add(2)
                continue
            if op == 0x60 and d >= 2:
                # RTS to a PEA'd constant (`PEA $317A; RTS` in the battle command
                # handlers): a jump to value + 1 in this bank, two bytes shallower
                rec = [r for r in saved if r[0] == d - 2 and r[1] == 2]
                if rec:
                    d -= 2
                    saved = tuple(r for r in saved if r[0] + r[1] <= d)
                    work.append(((pc & 0xFF0000) | ((rec[0][2][1] + 1) & 0xFFFF), m, x, d, saved, ro, False, cm, low))
                    continue
            if op in RET:
                if d != 0 or ro or cm & (0b011 if op == 0x60 else 0b111):
                    return None             # returns to another frame, or its address was overwritten
                exits.add((m, x, 0))
                kinds.add(2 if op == 0x60 else 3)
                continue
            n = push_bytes(op, m, x)
            if n is None:
                return None                 # stack depth would be unknown
            if op == 0x28:                          # PLP: only a P byte this walk pushed
                rec = [r for r in saved if r[0] == d - 1 and r[1] == 1]
                if not rec:
                    return None
                m, x = rec[0][2][1], rec[0][2][2]
                saved = tuple(r for r in saved if r[0] + r[1] <= d - 1)
            elif n > 0:                             # a push overwrites what was at those depths
                saved = tuple(r for r in saved if r[0] + r[1] <= d or r[0] >= d + n)
                if op == 0x08:
                    saved = saved + ((d, 1, ("P", m, x)),)
                elif op == 0xF4:
                    saved = saved + ((d, 2, ("W", int.from_bytes(b[1:3], "little"))),)
            elif n < 0:
                saved = tuple(r for r in saved if r[0] + r[1] <= d + n)
            d += n
            low = min(low, d)
            if op == 0xC2 and len(b) == 2:        # REP
                m = 0 if b[1] & 0x20 else m
                x = 0 if b[1] & 0x10 else x
            elif op == 0xE2 and len(b) == 2:      # SEP
                m = 1 if b[1] & 0x20 else m
                x = 1 if b[1] & 0x10 else x
            if op in (0x20, 0x22):
                t = (pc & 0xFF0000) | int.from_bytes(b[1:3], "little") if op == 0x20 \
                    else int.from_bytes(b[1:4], "little")
                ex = self.exit_widths(t, m, x)
                # An unprovable callee leaves both widths unknown here (assumed to
                # return to this continuation with the stack balanced, if it returns
                # here at all); a later REP/SEP or a PLP of a byte pushed above makes
                # them known again, a width-sized instruction before that refuses.
                # A callee that drops c bytes of this frame (callee cleanup) takes them
                # off the depth.
                em, ex_, c = ex if ex is not None else (None, None, 0)
                work.append((nxt, em, ex_, d - c, tuple(r for r in saved if r[0] + r[1] <= d - c), ro, False, cm, low))
                continue
            if op in BRANCH:
                work.append((rel(pc, nxt, b), m, x, d, saved, ro, False, cm, low))
            elif op in (0x80, 0x82):
                work.append((rel(pc, nxt, b), m, x, d, saved, ro, False, cm, low))
                continue
            elif op == 0x4C:
                work.append(((pc & 0xFF0000) | int.from_bytes(b[1:3], "little"), m, x, d, saved, ro, False, cm, low))
                continue
            work.append((nxt, m, x, d, saved, ro, False, cm, low))
        if not exits or (nonlocal_ and nonlocal_ != kinds):
            return None
        ms = {e[0] for e in exits}
        xs = {e[1] for e in exits}
        cs = {e[2] for e in exits}
        if len(cs) != 1:
            return None                     # paths drop different amounts: caller depth unknown
        if (len(ms) > 1 or len(xs) > 1) and None not in ms | xs:
            self.exit_sets[(entry, m0, x0)] = {(e[0], e[1]) for e in exits}
        return (ms.pop() if len(ms) == 1 else None, xs.pop() if len(xs) == 1 else None, cs.pop())


def call_targets(insns, dispatches=()):
    """Direct JSR/JSL targets, and the targets of pointer-table calls (`ptrcall` dispatches in the
    dispatch authority: JSR (abs,X) tables whose handlers return to the call's continuation)."""
    out = {int(t, 16) for dsp in dispatches if dsp.get("kind") == "ptrcall"
           for t in dsp.get("targets", ()) if int(t, 16) & 0xFFFF}
    for pc, b in insns.items():
        if b[0] == 0x20 and len(b) == 3:
            out.add((pc & 0xFF0000) | int.from_bytes(b[1:3], "little"))
        elif b[0] == 0x22 and len(b) == 4:
            out.add(int.from_bytes(b[1:4], "little"))
    return out


def existing_facts(overlay):
    facts = defaultdict(list)
    for f in sorted(Path(overlay).glob("bank*.cfg")):
        for line in f.read_text().splitlines():
            mm = FACT.match(line)
            if mm:
                facts[int(mm.group(2), 16)].append((mm.group(1), mm.group(3).split()))
    return facts


def main(auth_path, overlay, check=False):
    a = json.load(open(auth_path))
    insns = {int(i["pc24"], 16): bytes.fromhex(i["bytes"]) for i in a["instructions"]}
    facts = existing_facts(overlay)
    prover = Prover(insns, dispatches=a.get("dispatches", ()))
    new = defaultdict(list)
    agree = 0
    drop = {}                       # callee -> the contradicted fact lines
    proven_callees = set()
    targets = sorted(t for t in call_targets(insns, a.get("dispatches", ())) if t in insns)
    prover.settle(targets)
    for t in targets:
        if t not in insns:
            continue
        proofs = {}
        sets = {}
        for m in (0, 1):
            for x in (0, 1):
                ex = prover.exit_widths_fixed(t, m, x)
                if ex is not None and ex[:2] != (None, None):
                    proofs[(m, x)] = ex[:2]     # a flag may still be None (unproven)
                if ex is not None and None in ex[:2] and (t, m, x) in prover.exit_sets:
                    sets[(m, x)] = prover.exit_sets[(t, m, x)]
        if not proofs and not sets:
            continue
        bad = []
        for kind, args in facts.get(t, []):
            for (m, x), ex in proofs.items():
                if kind == "exit_mx_at":
                    claim = (int(args[0]), int(args[1]))
                elif kind == "exit_mx_variant" and (int(args[0]), int(args[1])) == (m, x):
                    claim = (int(args[2]), int(args[3]))
                else:
                    continue
                if all(p is None or p == c for p, c in zip(ex, claim)):
                    agree += 1
                else:
                    bad.append(f"{kind} {t:06x} {' '.join(args)} (code proves m{m}x{x} -> {ex[0]} {ex[1]})")
        if t in facts and not bad:
            continue                # existing facts stand (and agree where provable)
        if bad:
            drop[t] = bad
        proven_callees.add(t)
        for (m, x), ex in sorted(proofs.items()):
            if None not in ex:
                new[t >> 16].append(f"exit_mx_variant {t:06x} {m} {x} {ex[0]} {ex[1]}")
        for (m, x), es in sorted(sets.items()):
            new[t >> 16].append(f"exit_mx_set {t:06x} M{m}X{x} "
                                + ",".join(f"M{a}X{b}" for a, b in sorted(es)))
    nvar = sum(len(v) for v in new.values())
    print(f"proven exit widths: {nvar} facts on {len(proven_callees)} callees "
          f"({len(drop)} replacing facts the callee's code contradicts); "
          f"{agree} existing facts agree")
    for t, bad in sorted(drop.items()):
        for line in bad:
            print("  contradicted, dropped:", line)
    if check:
        return
    for f in sorted(Path(overlay).glob("bank*.cfg")):
        bank = int(f.stem[4:], 16)
        lines = f.read_text().splitlines()
        if any(int(b, 16) >> 16 == bank for b in [f"{t:06x}" for t in drop]):
            kept = []
            for line in lines:
                mm = FACT.match(line)
                if mm and int(mm.group(2), 16) in drop:
                    kept.append("# contradicted by the callee's code (prove_exit_widths.py): " + line.strip())
                else:
                    kept.append(line)
            lines = kept
        if new.get(bank):
            lines += ["", "# --- exit widths proven from the callee's own code (tools/prove_exit_widths.py)"]
            lines += new[bank]
        f.write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    args = [v for v in sys.argv[1:] if v != "--check"]
    if len(args) != 2:
        sys.exit(__doc__)
    main(*args, check="--check" in sys.argv)
