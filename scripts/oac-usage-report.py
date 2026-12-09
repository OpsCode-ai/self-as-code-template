#!/usr/bin/env python3
"""Turn the statusline's usage ledger into a report a business can read.

THE LEDGER
    The OaC statusline (oac-statusline.sh) refreshes one small JSON per Claude
    Code session under ~/.claude/oac-usage/sessions/ while the figures move:
    repo, mode, user, model, cost, duration, tokens, lines changed. It is
    per machine and outside every repo, so a statusline render never dirties
    a working tree.

THE COST
    `cost_usd` is Claude Code's own figure: token counts, including cache
    reads and writes, priced at list price per model, reset by /clear. For a
    Max or Pro subscriber it is what the session WOULD have cost via the API,
    not a charge (code.claude.com/docs/en/costs). Report it as usage, not as
    a bill.

THE REPORT
    One file per person, in the repo, at team/<handle>/usage.md: this month
    and the last, sessions, hours, cost, tokens, lines. Each person's machine
    writes their own file, so two people never write the same one. A repo
    total is the sum of the files, and this script prints it with --all.

Usage:
    python3 scripts/oac-usage-report.py                 # print, this repo, this machine
    python3 scripts/oac-usage-report.py --write         # write team/<handle>/usage.md
    python3 scripts/oac-usage-report.py --all           # every repo this machine has seen
    python3 scripts/oac-usage-report.py --repo <path>   # another repo's rows
    # --ledger <dir>  the sessions directory (tests)
    # --transcripts <dir>  where Claude Code keeps session transcripts (tests)
    # --handle <name> override the git-derived handle
    # --today YYYY-MM-DD  pin the month boundaries (tests)

THE TOKENS
    The ledger's own token fields are what the context window held at the last
    refresh, not a running total, so they read far too low. The running totals
    come from each session's transcript (~/.claude/projects/*/<id>.jsonl):
    Claude Code writes a `cost-state` record there with its own per-model
    figures, the same ones behind cost_usd. A session that never wrote one
    (still running, or it crashed) has every response added up once instead,
    marked as an estimate. What was read is kept beside the ledger in
    `derived/`, so the totals outlive the transcript.

THE REPO
    A session belongs to a repo when git says so: its recorded
    `git_common_dir`, or the git common dir of its folder. A worktree that has
    since been removed has neither, so the branch its transcript names is
    looked up in the repo (a branch, or a merged pull request from it). A
    session that started in the main clone and moved into the worktree names
    both, so the branch seen in the row's own folder wins.

Runs from a pack (scripts/) or from opscode-hq (code/scripts/); no imports
beyond the standard library.
"""
from __future__ import annotations

import argparse
import datetime as dt
import functools
import json
import os
import re
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

LEDGER = Path.home() / ".claude" / "oac-usage" / "sessions"
TRANSCRIPTS = Path.home() / ".claude" / "projects"
DAYS_PER_MONTH = 30.44
NOT_A_FEATURE_BRANCH = {"", "HEAD", "main", "master"}
BRANCH_KEY = re.compile(r'[,{]"gitBranch":"([^"\\]*)"')
CWD_KEY = re.compile(r'[,{]"cwd":"([^"\\]*)"')
CACHE_VERSION = 2


def load(ledger: Path) -> list[dict]:
    rows = []
    if not ledger.is_dir():
        return rows
    for p in sorted(ledger.glob("*.json")):
        try:
            r = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            continue
        if isinstance(r, dict) and r.get("session_id"):
            rows.append(r)
    return rows


def repo_root(path: Path) -> Path:
    try:
        out = subprocess.run(["git", "-C", str(path), "rev-parse", "--show-toplevel"],
                             capture_output=True, text=True, timeout=5)
        if out.returncode == 0 and out.stdout.strip():
            return Path(out.stdout.strip())
    except Exception:
        pass
    return path.resolve()


def git_out(path: Path, *args: str) -> str:
    try:
        r = subprocess.run(["git", "-C", str(path), *args], capture_output=True, text=True, timeout=20)
        return r.stdout.strip() if r.returncode == 0 else ""
    except Exception:
        return ""


@functools.lru_cache(maxsize=None)
def common_dir_of(path: Path) -> str:
    """The repo's shared git dir: the same for a clone and every worktree of it."""
    if not path.is_dir():
        return ""
    out = git_out(path, "rev-parse", "--path-format=absolute", "--git-common-dir")
    return os.path.normpath(out) if out else ""


def branches_for(info: dict | None, folder: str) -> list[str]:
    """The feature branches a session worked on, as its transcript records them.
    A session often starts in the main clone and moves into a worktree, so the
    branch seen in the row's own folder wins; else the one seen most."""
    pairs = [(str(c), str(b), int(n)) for c, b, n in ((info or {}).get("branches") or [])
             if str(b) not in NOT_A_FEATURE_BRANCH]
    base = folder.rstrip("/")
    here = [b for c, b, n in pairs if c == base or c.startswith(base + "/")]
    if here:
        return here
    pairs.sort(key=lambda p: -p[2])
    return [pairs[0][1]] if pairs else []


class Repo:
    """The repo a report is for, and the branches it knows."""

    def __init__(self, root: Path):
        self.root = root
        self.common = common_dir_of(root)
        self._branches: set[str] | None = None

    @property
    def name(self) -> str:
        """The main checkout's name, even when the report runs in a worktree."""
        if self.common and os.path.basename(self.common) == ".git":
            return os.path.basename(os.path.dirname(self.common))
        return self.root.name

    def knows_branch(self, branch: str) -> bool:
        if self._branches is None:
            names: set[str] = set()
            for ref in git_out(self.root, "for-each-ref", "--format=%(refname:short)",
                               "refs/heads", "refs/remotes").splitlines():
                names.add(ref)
                if ref.startswith("origin/"):
                    names.add(ref[len("origin/"):])
            for subject in git_out(self.root, "log", "--all", "--merges", "--format=%s").splitlines():
                m = re.match(r"Merge pull request #\d+ from [^/\s]+/(\S+)$", subject)
                if m:
                    names.add(m.group(1))
            self._branches = names
        return branch in self._branches


def same_repo(row: dict, repo: Repo, info: dict | None = None) -> bool:
    """A row belongs to a repo when git says it does: the git common dir the
    statusline recorded, else the common dir of the row's folder. A removed
    worktree has neither, so the branch its transcript names decides
    (same basename family is never enough)."""
    rp = str(row.get("repo") or "")
    if not rp:
        return False
    if Path(rp).resolve() == repo.root.resolve():
        return True
    if not repo.common:
        return False
    recorded = row.get("git_common_dir")
    if recorded:
        return os.path.normpath(str(recorded)) == repo.common
    here = common_dir_of(Path(rp))
    if here:
        return here == repo.common
    # A removed worktree, or a folder that is not a repo at all: the branches
    # the transcript names decide.
    return any(repo.knows_branch(b) for b in branches_for(info, rp))


def find_transcript(row: dict, transcripts: Path) -> Path | None:
    tp = row.get("transcript_path")
    if tp and Path(str(tp)).is_file():
        return Path(str(tp))
    sid = str(row.get("session_id") or "")
    if sid and transcripts.is_dir():
        hits = sorted(transcripts.glob(f"*/{sid}.jsonl"))
        if hits:
            return hits[0]
    return None


def _add(t: dict, inp, cw, cr, out) -> None:
    t["input"] += int(inp or 0)
    t["cache_write"] += int(cw or 0)
    t["cache_read"] += int(cr or 0)
    t["output"] += int(out or 0)


def read_transcript(path: Path) -> dict:
    """Running totals, the branch and the folder of one session, from its transcript.

    `claude` is Claude Code's own last cost-state record, summed over models,
    with the cost it covers. `transcript` adds up every response once (lines
    of one response repeat, one per content block), subagents included.
    """
    claude = None
    seen: dict = {}
    pairs: dict = defaultdict(int)
    files = [path] + sorted((path.parent / path.stem / "subagents").glob("*.jsonl"))
    for f in files:
        main_file = f == path
        try:
            fh = f.open(encoding="utf-8", errors="replace")
        except OSError:
            continue
        with fh:
            for line in fh:
                if main_file:
                    # Top-level keys only: a quote inside a nested string is escaped.
                    b = BRANCH_KEY.search(line)
                    if b and b.group(1):
                        c = CWD_KEY.search(line)
                        pairs[(c.group(1) if c else "", b.group(1))] += 1
                if not ('"usage"' in line or (main_file and '"cost-state"' in line)):
                    continue
                try:
                    e = json.loads(line)
                except ValueError:
                    continue
                if not isinstance(e, dict):
                    continue
                if main_file:
                    if e.get("type") == "cost-state" and isinstance(e.get("modelUsage"), dict):
                        t = {"input": 0, "cache_write": 0, "cache_read": 0, "output": 0}
                        for u in e["modelUsage"].values():
                            if isinstance(u, dict):
                                _add(t, u.get("inputTokens"), u.get("cacheCreationInputTokens"),
                                     u.get("cacheReadInputTokens"), u.get("outputTokens"))
                        try:
                            t["cost"] = float(e.get("totalCostUSD") or 0)
                        except (TypeError, ValueError):
                            t["cost"] = 0.0
                        claude = t
                        continue
                m = e.get("message")
                if isinstance(m, dict) and isinstance(m.get("usage"), dict):
                    key = (m.get("id"), e.get("requestId")) if m.get("id") else (str(f), e.get("uuid"))
                    seen[key] = m["usage"]
    summed = None
    if seen:
        summed = {"input": 0, "cache_write": 0, "cache_read": 0, "output": 0}
        for u in seen.values():
            _add(summed, u.get("input_tokens"), u.get("cache_creation_input_tokens"),
                 u.get("cache_read_input_tokens"), u.get("output_tokens"))
    top = sorted(pairs.items(), key=lambda kv: -kv[1])[:40]
    return {"v": CACHE_VERSION, "claude": claude, "transcript": summed,
            "branches": [[c, b, n] for (c, b), n in top]}


def session_info(row: dict, transcripts: Path, cache_dir: Path) -> dict:
    """What the session's transcript says, read once and kept in cache_dir so
    it outlives the transcript. Re-read only when the transcript has changed."""
    sid = str(row.get("session_id") or "")
    if not re.fullmatch(r"[A-Za-z0-9._-]{1,80}", sid):
        return {}
    cache = cache_dir / f"{sid}.json"
    try:
        cached = json.loads(cache.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        cached = {}
    path = find_transcript(row, transcripts)
    if path is None:
        return cached if isinstance(cached, dict) else {}
    try:
        st = path.stat()
    except OSError:
        return cached if isinstance(cached, dict) else {}
    stamp = [st.st_size, st.st_mtime_ns]
    if isinstance(cached, dict) and cached.get("stamp") == stamp and cached.get("v") == CACHE_VERSION:
        return cached
    info = read_transcript(path)
    info["stamp"] = stamp
    try:
        cache_dir.mkdir(parents=True, exist_ok=True)
        tmp = cache.with_suffix(".tmp")
        tmp.write_text(json.dumps(info), encoding="utf-8")
        os.replace(tmp, cache)
    except OSError:
        pass
    return info


def tokens_of(row: dict) -> tuple[dict, str]:
    """(tokens, source). `claude`: Claude Code's own totals, when they cover the
    session's whole cost. `estimate`: every response added up. `snapshot`: only
    the statusline's figure, what the context held, which reads low."""
    info = row.get("_info") or {}
    claude, summed = info.get("claude"), info.get("transcript")
    cost = float(row.get("cost_usd") or 0)
    if claude and float(claude.get("cost") or 0) >= cost * 0.98:
        return claude, "claude"
    if summed:
        return summed, "estimate"
    if claude:
        return claude, "estimate"
    return ({"input": int(row.get("input_tokens") or 0), "cache_write": 0, "cache_read": 0,
             "output": int(row.get("output_tokens") or 0)}, "snapshot")


def tokens_in(t: dict) -> int:
    return int(t.get("input") or 0) + int(t.get("cache_write") or 0) + int(t.get("cache_read") or 0)


def handle_of(root: Path) -> str:
    try:
        name = subprocess.run(["git", "-C", str(root), "config", "user.name"],
                              capture_output=True, text=True, timeout=5).stdout.strip()
    except Exception:
        name = ""
    first = re.sub(r"[^a-z0-9]+", "", name.split()[0].lower()) if name.split() else ""
    return first or (os.environ.get("USER") or "user").lower()


def month_of(row: dict) -> str:
    return str(row.get("started") or row.get("last_seen") or "")[:7]


def hours(ms) -> float:
    try:
        return round(float(ms) / 3_600_000, 2)
    except (TypeError, ValueError):
        return 0.0


def fnum(n) -> str:
    try:
        n = float(n)
    except (TypeError, ValueError):
        return "0"
    if n >= 1e9:
        return f"{n / 1e9:.1f}B"
    if n >= 1e6:
        return f"{n / 1e6:.1f}M"
    if n >= 1e3:
        return f"{n / 1e3:.1f}k"
    return f"{int(n)}"


def summarise(rows: list[dict]) -> dict:
    s = {"sessions": len(rows), "hours": 0.0, "api_hours": 0.0, "cost": 0.0,
         "in": 0, "cache_read": 0, "out": 0, "added": 0, "removed": 0,
         "sources": defaultdict(int), "modes": defaultdict(int), "models": defaultdict(int)}
    for r in rows:
        s["hours"] += hours(r.get("duration_ms"))
        s["api_hours"] += hours(r.get("api_ms"))
        s["cost"] += float(r.get("cost_usd") or 0)
        t, source = tokens_of(r)
        s["in"] += tokens_in(t)
        s["cache_read"] += int(t.get("cache_read") or 0)
        s["out"] += int(t.get("output") or 0)
        s["sources"][source] += 1
        s["added"] += int(r.get("lines_added") or 0)
        s["removed"] += int(r.get("lines_removed") or 0)
        s["modes"][r.get("mode") or "none"] += 1
        s["models"][r.get("model") or "?"] += 1
    s["hours"] = round(s["hours"], 2)
    s["api_hours"] = round(s["api_hours"], 2)
    s["cost"] = round(s["cost"], 2)
    return s


def render(rows: list[dict], *, handle: str, repo_name: str, today: dt.date, all_repos: bool) -> str:
    this_m = today.strftime("%Y-%m")
    last_m = (today.replace(day=1) - dt.timedelta(days=1)).strftime("%Y-%m")
    by_month: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        by_month[month_of(r)].append(r)

    lines = [
        "---",
        f'title: "Usage: {handle}' + ("" if all_repos else f", {repo_name}") + '"',
        "type: report",
        "audience: team",
        f"owner: {handle}",
        f"updated: {today.isoformat()}",
        "topics: [operations, tooling]",
        "tags: [usage, claude-code, ledger]",
        "---",
        "",
        f"# Usage: {handle}" + ("" if all_repos else f", {repo_name}"),
        "",
        "What Claude Code sessions in this repo used, its worktrees included, written",
        "by `oac-usage-report.py` from the statusline's ledger on this person's",
        "machine. Cost is Claude Code's own figure: tokens at list price per model,",
        "cache included, reset by `/clear`. On a Max or Pro plan it is what the work",
        "would have cost through the API, not a charge. Read it as effort, not as",
        "a bill. Tokens are each session's running totals from its transcript:",
        "everything sent and received, cache reads included, which are most of it.",
        "",
        "## By month",
        "",
        "| Month | Sessions | Hours | API hours | Cost (USD) | Tokens in | Tokens out | Lines +/- | Modes |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    months = sorted(by_month, reverse=True)
    for m in months:
        s = summarise(by_month[m])
        modes = ", ".join(f"{k} {v}" for k, v in sorted(s["modes"].items(), key=lambda kv: -kv[1]))
        lines.append(f"| {m} | {s['sessions']} | {s['hours']} | {s['api_hours']} | {s['cost']:.2f} | "
                     f"{fnum(s['in'])} | {fnum(s['out'])} | +{s['added']} / -{s['removed']} | {modes} |")
    if not months:
        lines.append("| (no sessions recorded yet) | | | | | | | | |")

    total = summarise(rows)
    cached = f" ({round(100 * total['cache_read'] / total['in'])}% cache reads)" if total["in"] else ""
    lines += ["", f"**All time:** {total['sessions']} sessions, {total['hours']} hours, "
                  f"{total['cost']:.2f} USD, {fnum(total['in'])} in{cached} / {fnum(total['out'])} out."]

    dates = sorted(d for d in (str(r.get("started") or "")[:10] for r in rows) if re.fullmatch(r"\d{4}-\d{2}-\d{2}", d))
    if dates:
        days = (dt.date.fromisoformat(dates[-1]) - dt.date.fromisoformat(dates[0])).days + 1
        if days >= 28:
            k = DAYS_PER_MONTH / days
            lines.append(f"**Average per month:** {total['cost'] * k:.2f} USD, {fnum(total['in'] * k)} in / "
                         f"{fnum(total['out'] * k)} out, over the {days} days from the first session to the last.")
        else:
            lines.append(f"**Average per month:** not yet. The ledger covers {days} day(s).")

    src = total["sources"]
    parts = []
    if src.get("claude"):
        parts.append(f"{src['claude']} from Claude Code's own totals")
    if src.get("estimate"):
        parts.append(f"{src['estimate']} added up from the transcript, an estimate (marked ~)")
    if src.get("snapshot"):
        parts.append(f"{src['snapshot']} from the statusline only, because the transcript is gone. That figure is "
                     "what the context held, not the total, so it reads low (marked ≥)")
    if parts:
        lines.append("**Where the token figures come from:** " + "; ".join(parts) + ".")

    recent = [r for r in rows if month_of(r) in (this_m, last_m)]
    recent.sort(key=lambda r: str(r.get("started") or ""), reverse=True)
    if recent:
        lines += ["", f"## Sessions, {last_m} and {this_m}", "",
                  "| Started | Mode | Model | Hours | Cost | Tokens in/out | Lines +/- | Repo |" if all_repos else
                  "| Started | Mode | Model | Hours | Cost | Tokens in/out | Lines +/- |",
                  "|---|---|---|---|---|---|---|---|" if all_repos else "|---|---|---|---|---|---|---|"]
        for r in recent[:60]:
            cost = r.get("cost_usd")
            t, source = tokens_of(r)
            mark = {"estimate": "~", "snapshot": "≥"}.get(source, "")
            row = (f"| {str(r.get('started') or '')[:16].replace('T', ' ')} | {r.get('mode') or ''} | {r.get('model') or '?'} | "
                   f"{hours(r.get('duration_ms'))} | {('%.2f' % cost) if isinstance(cost, (int, float)) else ''} | "
                   f"{mark}{fnum(tokens_in(t))} / {mark}{fnum(t.get('output'))} | "
                   f"+{int(r.get('lines_added') or 0)} / -{int(r.get('lines_removed') or 0)} |")
            if all_repos:
                row += f" {r.get('repo_name') or ''} |"
            lines.append(row)
        if len(recent) > 60:
            lines.append(f"| +{len(recent) - 60} more | | | | | | |" + (" |" if all_repos else ""))
    return "\n".join(lines) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--write", action="store_true", help="write team/<handle>/usage.md in the repo")
    ap.add_argument("--all", action="store_true", help="every repo this machine has seen")
    ap.add_argument("--repo", type=Path, default=Path.cwd())
    ap.add_argument("--ledger", type=Path, default=LEDGER)
    ap.add_argument("--transcripts", type=Path, default=TRANSCRIPTS)
    ap.add_argument("--handle")
    ap.add_argument("--today")
    args = ap.parse_args()

    root = repo_root(args.repo)
    repo = Repo(root)
    today = dt.date.fromisoformat(args.today) if args.today else dt.date.today()
    handle = args.handle or handle_of(root)
    cache_dir = args.ledger.parent / "derived"
    rows = load(args.ledger)
    kept = []
    for r in rows:
        info = None
        if not args.all:
            rp = str(r.get("repo") or "")
            # Only a folder git cannot place (removed, or not a repo) needs the
            # transcript to say where it belonged.
            if rp and not r.get("git_common_dir") and not common_dir_of(Path(rp)):
                info = session_info(r, args.transcripts, cache_dir)
            if not same_repo(r, repo, info):
                continue
        r["_info"] = info if info is not None else session_info(r, args.transcripts, cache_dir)
        kept.append(r)
    rows = kept
    text = render(rows, handle=handle, repo_name=repo.name, today=today, all_repos=args.all)

    if args.write:
        if args.all:
            sys.exit("oac-usage-report: --write is per repo; drop --all")
        out = root / "team" / handle / "usage.md"
        # A private space keeps its days at evidence/days/ (ADR-136 Rule 8),
        # unless it still has team/<handle>/ from an earlier pack.
        mf = root / ".oac" / "manifest.yml"
        try:
            is_self = mf.is_file() and re.search(r"^plane:\s*self\b", mf.read_text(encoding="utf-8"), re.M) is not None
        except OSError:
            is_self = False
        if is_self and ((root / "evidence" / "days").is_dir() or not (root / "team" / handle).is_dir()):
            out = root / "evidence" / "days" / "usage.md"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text, encoding="utf-8")
        print(f"wrote {out.relative_to(root)}: {len(rows)} session(s)")
        return 0
    sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
