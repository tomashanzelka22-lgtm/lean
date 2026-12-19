#!/usr/bin/env python3
"""Measure where Claude Code tokens go: per model, main session vs subagents.

Reads ~/.claude/projects/**/*.jsonl (pure stdlib, Python 3.9+).
Weighted "units" are a PROXY (API price ratios), not your real plan limit:
Anthropic does not publish how Pro limits convert from tokens.
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import statistics
import sys
import time

# price-ratio proxy, Haiku = 1. Override with --weights haiku=1,sonnet=3,opus=5
DEFAULT_WEIGHTS = {"haiku": 1.0, "sonnet": 3.0, "opus": 5.0}
# token-type ratios vs plain input (standard API pricing shape)
W_CACHE_WRITE, W_CACHE_READ, W_OUTPUT = 1.25, 0.1, 5.0


def family(model: str) -> str:
    m = (model or "").lower()
    for f in ("haiku", "sonnet", "opus"):
        if f in m:
            return f
    return "other"


def units(u: dict, fam: str, weights: dict) -> float:
    raw = (u["in"] + W_CACHE_WRITE * u["cw"] + W_CACHE_READ * u["cr"] + W_OUTPUT * u["out"])
    return raw * weights.get(fam, weights.get("sonnet", 3.0))


def read_file(path: str):
    """Yield one usage dict per API message (records repeat per content block: dedupe by id)."""
    last = {}
    order = []
    bad = 0
    with open(path, encoding="utf-8", errors="replace") as fh:
        for line in fh:
            try:
                d = json.loads(line)
            except ValueError:
                bad += 1
                continue
            if d.get("type") != "assistant":
                continue
            msg = d.get("message") or {}
            us = msg.get("usage")
            if not isinstance(us, dict):
                continue
            mid = msg.get("id") or d.get("uuid") or str(len(order))
            if mid not in last:
                order.append(mid)
            last[mid] = {
                "model": msg.get("model") or d.get("requestedModel") or "?",
                "in": us.get("input_tokens") or 0,
                "cw": us.get("cache_creation_input_tokens") or 0,
                "cr": us.get("cache_read_input_tokens") or 0,
                "out": us.get("output_tokens") or 0,
            }
    return [last[i] for i in order], bad


def scan(root: str, since_days, project: str):
    files = glob.glob(os.path.join(root, "**", "*.jsonl"), recursive=True)
    cutoff = time.time() - since_days * 86400 if since_days else 0
    rows, bad_total = [], 0
    for f in files:
        if project and project not in f:
            continue
        if cutoff and os.path.getmtime(f) < cutoff:
            continue
        msgs, bad = read_file(f)
        bad_total += bad
        if not msgs:
            continue
        sub = os.sep + "subagents" + os.sep in f
        # session id = folder above "subagents", or the file stem
        sess = os.path.basename(os.path.dirname(os.path.dirname(f))) if sub else os.path.splitext(os.path.basename(f))[0]
        rows.append({"file": f, "sub": sub, "session": sess, "msgs": msgs})
    return rows, bad_total


def report(rows, weights):
    by = {}  # (kind, family) -> totals
    sessions = {}
    startups = []  # tokens in the first call of each subagent = start cost
    n_sub = 0
    for r in rows:
        kind = "subagent" if r["sub"] else "main"
        if r["sub"]:
            n_sub += 1
            m0 = r["msgs"][0]
            startups.append(m0["in"] + m0["cw"] + m0["cr"])
        for m in r["msgs"]:
            fam = family(m["model"])
            t = by.setdefault((kind, fam), {"calls": 0, "in": 0, "cw": 0, "cr": 0, "out": 0, "units": 0.0})
            t["calls"] += 1
            for k in ("in", "cw", "cr", "out"):
                t[k] += m[k]
            u = units(m, fam, weights)
            t["units"] += u
            s = sessions.setdefault(r["session"], {"main": 0.0, "subagent": 0.0, "agents": 0})
            s[kind] += u
        if r["sub"]:
            sessions[r["session"]]["agents"] += 1
    total = sum(t["units"] for t in by.values())
    sub_units = sum(t["units"] for (k, _), t in by.items() if k == "subagent")
    # what-if: every subagent call priced as Haiku
    sub_as_haiku = 0.0
    for r in rows:
        if r["sub"]:
            for m in r["msgs"]:
                sub_as_haiku += units(m, "haiku", weights)
    return {
        "total_units": round(total),
        "subagent_units": round(sub_units),
        "subagent_share": round(sub_units / total, 3) if total else 0,
        "subagent_units_if_all_haiku": round(sub_as_haiku),
        "possible_saving_units": round(sub_units - sub_as_haiku),
        "subagent_count": n_sub,
        "startup_tokens_median": int(statistics.median(startups)) if startups else 0,
        "startup_tokens_max": max(startups) if startups else 0,
        "by_model": [
            {"kind": k, "family": f, **{x: (round(v) if x == "units" else v) for x, v in t.items()}}
            for (k, f), t in sorted(by.items())
        ],
        "top_sessions": sorted(
            ({"session": s, "units": round(v["main"] + v["subagent"]), "subagent_units": round(v["subagent"]), "agents": v["agents"]}
             for s, v in sessions.items()),
            key=lambda x: -x["units"])[:5],
    }


def audit():
    """Static checks that silently defeat model routing."""
    out = []
    env = os.environ.get("CLAUDE_CODE_SUBAGENT_MODEL")
    out.append("CLAUDE_CODE_SUBAGENT_MODEL=%s%s" % (
        env or "(unset)", "  <- overrides per-agent model: frontmatter" if env else ""))
    for d in (os.path.expanduser("~/.claude/agents"), os.path.join(os.getcwd(), ".claude", "agents")):
        for f in sorted(glob.glob(os.path.join(d, "*.md"))):
            head = open(f, encoding="utf-8", errors="replace").read(1500).split("---")
            fm = head[1] if len(head) > 2 else ""
            if "model:" not in fm:
                out.append("agent without model (inherits main model): " + f)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--root", default=os.path.expanduser("~/.claude/projects"))
    ap.add_argument("--since", type=float, default=7, help="only files modified in last N days (0 = all)")
    ap.add_argument("--project", default="", help="substring of the project folder name")
    ap.add_argument("--weights", default="", help="e.g. haiku=1,sonnet=3,opus=5")
    ap.add_argument("--audit", action="store_true", help="also check env var / agent files")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)

    weights = dict(DEFAULT_WEIGHTS)
    if a.weights:
        try:
            weights.update({k: float(v) for k, v in (p.split("=") for p in a.weights.split(","))})
        except ValueError:
            sys.exit("bad --weights, use haiku=1,sonnet=3,opus=5")
    if not os.path.isdir(a.root):
        sys.exit("no such folder: " + a.root)

    rows, bad = scan(a.root, a.since, a.project)
    if not rows:
        sys.exit("no transcripts with usage found under %s (last %s days)" % (a.root, a.since or "all"))
    rep = report(rows, weights)
    rep["skipped_bad_lines"] = bad
    rep["weights"] = weights
    if a.audit:
        rep["audit"] = audit()

    if a.json:
        print(json.dumps(rep, indent=2))
        return
    print("units = price-ratio proxy (Haiku=1), NOT your plan limit\n")
    print("%-9s %-7s %6s %12s %12s %10s %10s" % ("kind", "model", "calls", "in+cache_w", "cache_read", "output", "units"))
    for r in rep["by_model"]:
        print("%-9s %-7s %6d %12d %12d %10d %10d" % (r["kind"], r["family"], r["calls"], r["in"] + r["cw"], r["cr"], r["out"], r["units"]))
    print("\ntotal units          : %d" % rep["total_units"])
    print("subagent share       : %.0f%% (%d agents)" % (rep["subagent_share"] * 100, rep["subagent_count"]))
    print("subagent start cost  : median %d tokens, max %d (first call, before any work)" % (rep["startup_tokens_median"], rep["startup_tokens_max"]))
    print("if subagents = Haiku : %d units -> save %d" % (rep["subagent_units_if_all_haiku"], rep["possible_saving_units"]))
    print("\ntop sessions:")
    for s in rep["top_sessions"]:
        print("  %s  %d units (subagents %d, %d agents)" % (s["session"][:36], s["units"], s["subagent_units"], s["agents"]))
    if bad:
        print("\nskipped %d unreadable lines" % bad)
    for line in rep.get("audit", []):
        print("audit: " + line)


if __name__ == "__main__":
    main()
