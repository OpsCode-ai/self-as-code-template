#!/usr/bin/env python3
"""Draw the future self journey: from the future me back to today (`/sac journey`).

WHY THIS EXISTS
    In the Christchurch room (19 November 2026) people made their journey by
    asking Claude to 'make my future self journey from vision.md', and each
    one came out however the model felt like drawing it that day: the
    vibe-coded look (Adam, 19 November: 'the step 3 needs to be a standard by
    default'). This draws it the same way every time, as a designed page, in
    the person's own look. A person asks for it and gets the standard, never a
    guess.

WHAT IT SHOWS
    The future me at the top, in large type. Then the road, read downwards
    from 20 years to today: 20, 10 and 5 years, the six-month leap, the next
    review, this week, tomorrow, today. The space between two stops is time,
    squeezed (a log scale), so the near stops get the most room. The far
    road is dashed; from the leap down to today it is solid, in the accent.
    Then what keeps them on track: the days to the leap and to the review,
    the daily steps, this week's three from `projects/weeks/`, the floor and
    the cut. Last, why they exist.

THE LOOK
    standards/brand.md: the ink, the paper, the one accent, the typeface, the
    movement and the letterhead (ADR-137). Every colour is a blend of the
    three, icons come from the element library in the look's one set
    (ADR-138), and `oac-vision.py check` passes on the page. A seed, or no
    file, is plain black on white.

WHAT LEAVES THE LAPTOP
    Nothing. No network call, no script tag, fonts embedded from disk.

HOW IT READS
    The plan through sac-dashboard.py's own reader, which ships beside this
    one, so the two pages never disagree about what the plan says.

Usage:
    python3 scripts/sac-journey.py [root] [--out PATH] [--no-open] [--today YYYY-MM-DD]
"""
from __future__ import annotations

import argparse
import importlib.util
import math
import re
import sys
import webbrowser
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib.brand import PLAIN, read as read_brand  # noqa: E402
from lib.frontmatter import body as fm_body, frontmatter  # noqa: E402

try:  # the element library ships in both packs; a page still draws without it
    from lib import library  # noqa: E402
except Exception:  # pragma: no cover
    library = None

HERE = Path(__file__).resolve().parent
OUT = Path(".oac") / "journey.html"
LEAP_DAYS = 182

# One set per page, as the look says. Each name is checked against the
# library when drawn; a missing one draws nothing rather than a guess.
ICONS = {
    "carbon": {"leap": "rocket", "review": "calendar", "today": "location", "step": "checkmark",
               "task": "task", "done": "task--complete", "far": "flag"},
    "lucide": {"leap": "rocket", "review": "calendar", "today": "map-pin", "step": "check",
               "task": "circle", "done": "circle-check", "far": "flag"},
}


def _dashboard():
    spec = importlib.util.spec_from_file_location("sac_dashboard", HERE / "sac-dashboard.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


D = _dashboard()
esc, inline, first_line, plain_lines = D.esc, D.inline, D.first_line, D.plain_lines


# ── Reading ──────────────────────────────────────────────────────────────────

def parse_day(value) -> date | None:
    if isinstance(value, date):
        return value
    m = re.match(r"^\s*(\d{4})-(\d{2})-(\d{2})", str(value or ""))
    if not m:
        return None
    try:
        return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    except ValueError:
        return None


def read_week(root: Path, today: date) -> dict | None:
    """This week's page from projects/weeks/: the three, and today's line.
    The current ISO week first, else the latest one before it."""
    d = root / "projects" / "weeks"
    if not d.is_dir():
        return None
    year, wk, _ = today.isocalendar()
    want = f"{year}-w{wk:02d}"
    pages = sorted(p for p in d.glob("*.md") if re.match(r"^\d{4}-w\d{2}$", p.stem, re.I))
    pick = next((p for p in pages if p.stem.lower() == want), None)
    if pick is None:
        older = [p for p in pages if p.stem.lower() <= want]
        if not older:
            return None
        pick = older[-1]
    raw = pick.read_text(encoding="utf-8", errors="replace")
    fields = frontmatter(raw)
    _title, sections = D.split_h2(fm_body(raw))
    out = {"name": pick.stem, "current": pick.stem.lower() == want, "status": str(fields.get("status") or ""),
           "three": [], "today": None}
    day_abbr = today.strftime("%a").lower()
    for heading, text in sections:
        h = D.norm_heading(heading)
        if h == "three":
            for ln in plain_lines(text):
                m = re.match(r"^(?:[-*•]|\d+[.)])\s+(.+)$", ln)
                if not m:
                    continue
                item = m.group(1).strip()
                done = False
                cb = re.match(r"^\[( |x|X)\]\s*(.+)$", item)
                if cb:
                    done, item = cb.group(1).lower() == "x", cb.group(2)
                elif re.match(r"^(?:✓|done[:.])\s*", item, re.I):
                    done, item = True, re.sub(r"^(?:✓|done[:.])\s*", "", item, flags=re.I)
                out["three"].append((item, done))
        elif h == "days":
            for ln in plain_lines(text):
                m = re.match(r"^(?:[-*•]\s+)?([A-Za-z]{3})[a-z]*:\s*(.+)$", ln)
                if m and m.group(1).lower() == day_abbr:
                    out["today"] = m.group(2)
    return out


def wdm(d: date) -> str:
    """'Thu 19 Nov', built by hand: the no-padding day flag is not on Windows."""
    return f"{d:%a} {d.day} {d:%b}"


def stops_for(plan: dict, today: date) -> list[dict]:
    """The road, furthest first. Each stop: label, when, text, days away."""
    s, f = plan["sections"], plan["fields"]
    stops: list[dict] = []
    rungs = dict(plan["rungs"])
    horizon = max(rungs) if rungs else 20
    for y in sorted({horizon, 10, 5, *rungs.keys()}, reverse=True):
        if y > horizon:
            continue
        text = rungs.get(y)
        if text is None and y == horizon and plan["picture"]:
            text = plan["picture"][0]
        stops.append({"key": "far", "label": f"In {y} years", "when": str(today.year + y),
                      "text": text, "days": y * 365})
    start = parse_day(f.get("last_raised")) or today
    leap_end = start + timedelta(days=LEAP_DAYS)
    if leap_end < today:
        leap_end = today
    stops.append({"key": "leap", "label": "My one big leap", "when": leap_end.strftime("%b %Y"),
                  "text": first_line(s.get("rewrite")), "days": max((leap_end - today).days, 2),
                  "start": start, "end": leap_end})
    review_day = parse_day(f.get("next_raise"))
    review_text = first_line(s.get("review"))
    if review_day and review_text:  # the date is already beside it
        review_text = re.sub(r"^\s*\d{1,2}\s+[A-Za-z]+\s+\d{4}[.,:;]?\s*", "", review_text) or review_text
    if review_day or review_text:
        stops.append({"key": "review", "label": "My next review",
                      "when": f"{review_day.day} {review_day:%b %Y}" if review_day else "",
                      "text": review_text, "days": max((review_day - today).days, 2) if review_day else 90,
                      "date": review_day})
    to_sunday = 6 - today.weekday()
    stops.append({"key": "week", "label": "This week", "when": "by " + wdm(today + timedelta(days=to_sunday)),
                  "text": plan["this_week"], "days": max(to_sunday, 2)})
    stops.append({"key": "tomorrow", "label": "Tomorrow", "when": wdm(today + timedelta(days=1)),
                  "text": plan["tomorrow"], "days": 1})
    stops.append({"key": "today", "label": "Today", "when": wdm(today),
                  "text": plan["about"][0] if plan["about"] else None, "days": 0})
    # Furthest first, and a review further out than the leap sits above it.
    stops.sort(key=lambda st: -st["days"])
    return stops


# ── Drawing ──────────────────────────────────────────────────────────────────

def gap_px(far_days: int, near_days: int) -> int:
    """The room between two stops: time, squeezed, so the near road is long."""
    span = math.log10(far_days + 1) - math.log10(near_days + 1)
    return int(min(190, max(34, span * 150)))


class Icons:
    def __init__(self, look: dict):
        self.set = library.set_of(look) if library else "carbon"

    def __call__(self, key: str, size: str = "1.05em") -> str:
        if library is None:
            return ""
        name = ICONS.get(self.set, ICONS["carbon"]).get(key)
        try:
            return library.icon(name, size=size, icon_set=self.set) if name else ""
        except Exception:
            return ""


CSS = """
*{box-sizing:border-box}
html{background:var(--paper)}
body{margin:0;background:var(--paper);color:var(--ink);font:17px/1.55 var(--font);-webkit-font-smoothing:antialiased;text-rendering:optimizeLegibility}
.wrap{max-width:880px;margin:0 auto;padding:48px 16px 80px}
.lbl{font:600 13px/1.3 var(--font);letter-spacing:.02em;color:var(--muted);margin:0}
.lib-letterhead .who{font-weight:600}
.title{font-size:15px;color:var(--muted);margin:28px 0 0}
.future{margin:14px 0 0;font-size:clamp(23px,3.6vw,36px);line-height:1.28;font-weight:300;letter-spacing:-.012em;max-width:30em}
.future strong{font-weight:500}
.how{margin:22px 0 0;color:var(--muted);font-size:15px;display:flex;gap:8px;align-items:center}
.how .lib-icon{color:var(--accent)}
/* The road: when, the line, what */
.road{margin:56px 0 0;position:relative}
.stop{display:grid;grid-template-columns:104px 24px 1fr;column-gap:16px;position:relative;padding-bottom:var(--gap,40px)}
.stop:last-child{padding-bottom:0}
.when{text-align:right;color:var(--muted);font-size:14px;line-height:1.5;font-variant-numeric:tabular-nums;padding-top:1px}
.dot{justify-self:center;width:14px;height:14px;margin-top:5px;border-radius:50%;background:var(--paper);border:2px solid var(--accent);position:relative;z-index:1}
.stop.far .dot{border-color:var(--muted)}
.stop:not(:last-child)::before{content:'';position:absolute;left:calc(104px + 16px + 11px);top:21px;bottom:-5px;border-left:2px solid var(--accent)}
.stop.far:not(:last-child)::before{border-left:2px dashed var(--line)}
.what{min-width:0;overflow-wrap:break-word}
.what .lbl{display:flex;gap:7px;align-items:center;color:var(--ink)}
.what .lbl .lib-icon{color:var(--accent)}
.what p{margin:3px 0 0;max-width:36em}
.stop.far .what p{color:var(--muted)}
.stop.leap .what p{font-size:20px;line-height:1.4;color:var(--ink)}
.stop.today .dot{width:20px;height:20px;margin-top:2px;background:var(--accent);box-shadow:0 0 0 5px var(--accent-soft)}
.stop.today .what .lbl{font-size:15px}
.stop.today .what p{font-size:19px}
.blank{color:var(--muted);font-style:italic}
.scale{margin:28px 0 0 136px;color:var(--muted);font-size:13px;max-width:34em}
/* On track */
.track{margin:72px 0 0;border-top:1px solid var(--line);padding-top:28px}
h2{font-size:24px;line-height:1.2;letter-spacing:-.01em;margin:6px 0 0;font-weight:600}
.counts{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:24px;margin:28px 0 0}
.count .n{font-size:44px;line-height:1;font-weight:300;letter-spacing:-.02em}
.count .of{color:var(--muted);font-size:14px;margin-top:6px}
.bar{height:3px;background:var(--line);margin-top:12px;position:relative;overflow:hidden}
.bar i{position:absolute;inset:0 auto 0 0;background:var(--accent);transform-origin:left center}
.cols{display:grid;grid-template-columns:1fr 1fr;gap:40px;margin:44px 0 0}
.list{list-style:none;padding:0;margin:12px 0 0}
.list li{display:grid;grid-template-columns:22px 1fr;gap:8px;padding:9px 0;border-bottom:1px solid var(--soft)}
.list li:last-child{border-bottom:0}
.list .lib-icon{margin-top:4px;color:var(--accent)}
.list li.done span{color:var(--muted);text-decoration:line-through;text-decoration-color:var(--line)}
.side{margin:14px 0 0;color:var(--muted);font-size:15px}
.side b{color:var(--ink);font-weight:600}
.guard{margin:44px 0 0;display:grid;grid-template-columns:1fr 1fr;gap:40px}
.guard .vals{margin:10px 0 0;padding:0;list-style:none}
.guard .vals li{padding:6px 0}
.guard .vals b{font-weight:600}
.guard .vals span{color:var(--muted)}
.guard p{margin:8px 0 0}
.why{margin:80px 0 0}
.why .rule{height:2px;width:56px;background:var(--accent)}
.why p{margin:18px 0 0;font-size:clamp(22px,3vw,30px);line-height:1.35;font-weight:300;letter-spacing:-.01em;max-width:28em}
footer{margin:64px 0 0;color:var(--muted);font-size:13px}
code{font:12.5px/1.4 'JetBrains Mono',ui-monospace,monospace;background:var(--soft);padding:1px 5px;border-radius:4px}
@media (max-width:620px){
  .stop{grid-template-columns:18px 1fr;column-gap:14px}
  .when{grid-column:2;grid-row:1;text-align:left;font-size:13px;padding:0}
  .dot{grid-column:1;grid-row:1 / span 2}
  .what{grid-column:2}
  .stop{padding-bottom:min(var(--gap,40px),110px)}
  .stop:not(:last-child)::before{left:8px}
  .scale{margin-left:32px}
  .cols,.guard{grid-template-columns:1fr;gap:32px}
}
"""

MOVE_CSS = """
@media (prefers-reduced-motion:no-preference){
  @keyframes journey-breathe{0%,100%{box-shadow:0 0 0 5px var(--accent-soft)}50%{box-shadow:0 0 0 11px var(--accent-soft)}}
  .stop.today .dot{animation:journey-breathe 3.6s ease-in-out infinite}
}
"""


def text_or_blank(text: str | None, blank: str = "Not written yet.") -> str:
    return f"<p>{inline(text)}</p>" if text else f'<p class="blank">{esc(blank)}</p>'


def render(plan: dict, week: dict | None, today: date, look: dict | None = None) -> str:
    look = look or dict(PLAIN)
    ic = Icons(look)
    s = plan["sections"]
    name = look.get("letterhead") or plan["name"]
    moving = str(look.get("movement") or "none").strip().lower() not in ("none", "no", "still", "")
    parts: list[str] = []

    # Letterhead, then the future me.
    parts.append('<header class="lib-letterhead"><div class="who">' + esc(name) + "</div>"
                 + (f'<div class="under">{esc(look["under"])}</div>' if look.get("under") else "")
                 + '<div class="rule"></div></header>')
    parts.append('<p class="title">My future self journey</p>')
    if not plan["written"]:
        parts.append('<p class="future">Nothing written yet.</p>'
                     '<p class="how">Type <code>/sac</code> and answer the questions. This page draws what you write.</p>')
    else:
        future = plan["picture"][0] if plan["picture"] else (plan["rungs"][0][1] if plan["rungs"] else None)
        parts.append(f'<p class="future">{inline(future)}</p>' if future else '<p class="future blank">Who I\'m becoming: not written yet.</p>')
        parts.append(f'<p class="how">{ic("far")}Read down: from the future me, back to today.</p>')

    # The road.
    stops = stops_for(plan, today)
    rows = []
    for i, st in enumerate(stops):
        nxt = stops[i + 1] if i + 1 < len(stops) else None
        gap = gap_px(st["days"], nxt["days"]) if nxt else 0
        icon = ic(st["key"]) if st["key"] in ("leap", "review", "today") else ""
        rows.append(f'<div class="stop {st["key"]}" style="--gap:{gap}px">'
                    f'<div class="when">{esc(st["when"])}</div><div class="dot"></div>'
                    f'<div class="what"><p class="lbl">{icon}{esc(st["label"])}</p>'
                    + text_or_blank(st["text"]) + "</div></div>")
    parts.append(f'<section class="road" aria-label="From the future me to today">{"".join(rows)}</section>')
    parts.append('<p class="scale">The space between two stops is time, squeezed: the closer a stop is to today, '
                 "the more room it gets. The dashed road is still far off. The solid road is the part you walk now.</p>")

    # On track: the numbers.
    leap = next((st for st in stops if st["key"] == "leap"), None)
    review = next((st for st in stops if st["key"] == "review"), None)
    counts = []
    if leap:
        total = max((leap["end"] - leap["start"]).days, 1)
        gone = min(max((today - leap["start"]).days, 0), total)
        left = (leap["end"] - today).days
        bar_cls = "fx-grow" if moving else ""
        counts.append(f'<div class="count"><div class="n lib-num">{left}</div>'
                      f'<div class="of">day{"s" if left != 1 else ""} left in my leap, to {esc(leap["when"])}</div>'
                      f'<div class="bar" role="img" aria-label="{gone} of {total} days gone"><i class="{bar_cls}" style="width:{round(100 * gone / total)}%"></i></div></div>')
    if review and review.get("date"):
        left = (review["date"] - today).days
        counts.append(f'<div class="count"><div class="n lib-num">{max(left, 0)}</div>'
                      f'<div class="of">{"days to my next review" if left > 0 else "my review is due"}</div></div>')
    steps = plan["steps"]
    counts.append(f'<div class="count"><div class="n lib-num">{len(steps)}</div>'
                  f'<div class="of">thing{"s" if len(steps) != 1 else ""} I do every day, no matter what</div></div>')

    # On track: every day, and this week.
    step_items = "".join(f'<li>{ic("step")}<span>{inline(re.sub(r"^(?:[-*•]|\d+[.)])\s+", "", x))}</span></li>' for x in steps)
    every_day = (f'<ul class="list">{step_items}</ul>' if step_items else text_or_blank(None))
    if plan["tomorrow"]:
        every_day += f'<p class="side"><b>Tomorrow:</b> {inline(plan["tomorrow"])}</p>'

    if week and week["three"]:
        done = sum(1 for _, d in week["three"] if d)
        items = "".join(f'<li class="{"done" if d else ""}">{ic("done" if d else "task")}<span>{inline(t)}</span></li>' for t, d in week["three"])
        wk = (f'<ul class="list">{items}</ul><p class="side"><b>{done} of {len(week["three"])} done</b>'
              + ("" if week["current"] else ", from my last planned week") + "</p>")
        if week.get("today"):
            wk += f'<p class="side"><b>Today:</b> {inline(week["today"])}</p>'
    else:
        wk = text_or_blank(plan["this_week"], "No week planned yet.")
        wk += '<p class="side">Type <code>/sac week</code> and it plans the week with you: three things, each one serving the leap or holding the floor.</p>'

    parts.append('<section class="track"><p class="lbl">Staying on track</p><h2>The bridge back to today</h2>'
                 f'<div class="counts">{"".join(counts)}</div>'
                 f'<div class="cols"><div><p class="lbl">Every day</p>{every_day}</div>'
                 f'<div><p class="lbl">This week</p>{wk}</div></div>')

    # The floor and the cut.
    vals = "".join(f'<li><b>{esc(n)}</b>' + (f'<span>: {inline(w)}</span>' if w else "") + "</li>" for n, w in plan["values"])
    floor_html = (f'<ul class="vals">{vals}</ul>' if vals else "") + (D.prose(s["floor"]) if s.get("floor") else "")
    parts.append('<div class="guard">'
                 f'<div><p class="lbl">What I never drop below</p>{floor_html or text_or_blank(None)}</div>'
                 f'<div><p class="lbl">What I hand over, stop or say no to</p>{D.prose(s["cut"]) if s.get("cut") else text_or_blank(None)}</div>'
                 "</div></section>")

    # Why.
    why = first_line(s.get("readme"))
    if why:
        parts.append(f'<section class="why"><div class="rule"></div><p>{inline(why)}</p></section>')

    parts.append(f'<footer>Drawn on this laptop from my plan on {esc(f"{today.day} {today:%B %Y}")}. Nothing left it. '
                 "Draw it again any time: <code>/sac journey</code>.</footer>")

    lib_css = (library.elements_css() + library.effects_css()) if library else ""
    return ("<!doctype html>\n<html lang=\"en\"><head><meta charset=\"utf-8\">"
            "<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">"
            f"<title>{esc(name)}: my future self journey</title>"
            f"<style>{D.root_css(look)}{D.font_css()}{lib_css}{CSS}{MOVE_CSS if moving else ''}</style></head>"
            f"<body><div class=\"wrap\">{''.join(parts)}</div></body></html>\n")


# ── Main ─────────────────────────────────────────────────────────────────────

def build(root: Path, out: Path, today: date | None = None) -> Path:
    today = today or date.today()
    plan = D.read_plan(D.find_spine(root), root)
    page = render(plan, read_week(root, today), today, look=read_brand(root))
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page, encoding="utf-8")
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Draw your future self journey: from the future you back to today.")
    ap.add_argument("root", nargs="?", default=".", help="your private repo (default: here)")
    ap.add_argument("--out", type=Path, default=None, help=f"where to write the page (default: {OUT})")
    ap.add_argument("--no-open", action="store_true", help="write the page, do not open the browser")
    ap.add_argument("--today", default=None, help="draw as if today were this date (YYYY-MM-DD)")
    args = ap.parse_args(argv)
    root = Path(args.root).resolve()
    out = (args.out or (root / OUT)).resolve()
    today = parse_day(args.today) if args.today else None
    build(root, out, today)
    print(f"drawn: {out}")
    if D.find_spine(root) is None:
        print("no self-as-code.md here yet, so the page says to run /sac")
    if not args.no_open:
        try:
            webbrowser.open(out.as_uri())
        except Exception as e:  # a headless machine, or no browser registered
            print(f"could not open a browser ({e}); open the file yourself")
    return 0


if __name__ == "__main__":
    sys.exit(main())
