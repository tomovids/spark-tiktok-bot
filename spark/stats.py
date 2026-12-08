"""What works on the Spark account (state/stats.json).

Once a day the bot reads the account's public posts (views, likes, comments, shares) and matches
each one back to the draft it came from (state/history.json) by its title or caption, which gives
it a format. Every post is scored on its views at 3 days old, against the median of recent posts.

The format mix then follows the results: a format whose posts beat the account's median gets a
bigger share of the rotation, one that lags gets a smaller one. Every format keeps a minimum share,
so new ideas keep being tested and a format can come back if it starts working.
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parent.parent
STATS = ROOT / "state" / "stats.json"

SCORE_AGE_H = 72            # posts are compared on their views at this age
KEEP_SNAPSHOTS_H = 14 * 24
MIN_POSTS = 2               # scored posts a format needs before its share changes
WEIGHT_RANGE = (0.35, 2.5)  # how far a format's share can move from the rotation
MIN_SHARE = 0.04            # every format keeps at least this share


def load(path: Path = STATS) -> dict:
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return {"account": [], "videos": {}, "updated": None}


def save(stats: dict, path: Path = STATS) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(stats, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", (text or "").lower())


def _words(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9']+", (text or "").lower()))


def _key(p: dict) -> str:
    return p.get("publish_id") or f"{p.get('name')}|{p.get('title')}"


def match_post(video: dict, posts: list[dict], taken: set[str]) -> int | None:
    """Index of the draft this TikTok post came from: its title, or the first line of its caption,
    appears in the post's text (TikTok may keep either), else the closest title by words."""
    text = (video.get("title") or "") + " " + (video.get("video_description") or "")
    nt = _norm(text)
    created = datetime.fromtimestamp(int(video.get("create_time") or 0), timezone.utc)
    best, best_score = None, 0.0
    for i, p in enumerate(posts):
        if _key(p) in taken or not p.get("title"):
            continue
        sent = p.get("sent_at")
        if sent and created < datetime.fromisoformat(sent).astimezone(timezone.utc) - timedelta(hours=1):
            continue                    # posted before this draft existed
        if len(_norm(p["title"])) >= 15 and _norm(p["title"]) in nt:
            return i
        intro = _norm((p.get("caption") or "").split("\n")[0])[:80]
        if len(intro) >= 25 and intro in nt:
            return i
        hw, tw = _words(p["title"]), _words(text)
        if hw:
            score = len(hw & tw) / len(hw)
            if score > best_score:
                best, best_score = i, score
    return best if best_score >= 0.75 else None


def update(stats: dict, account: dict, videos: list[dict], posts: list[dict], now: datetime | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    today = now.date().isoformat()
    acc = {"date": today, "followers": account.get("follower_count"), "likes": account.get("likes_count"),
           "videos": account.get("video_count"), "total_views": sum(int(v.get("view_count") or 0) for v in videos)}
    stats["account"] = [a for a in stats.get("account", []) if a["date"] != today] + [acc]
    known = stats.setdefault("videos", {})
    taken = {v["post_key"] for v in known.values() if v.get("post_key")}
    drafts = [p for p in posts if p.get("status") in ("SEND_TO_USER_INBOX", "PUBLISH_COMPLETE")]
    for v in videos:
        vid = str(v["id"])
        rec = known.setdefault(vid, {"id": vid, "snapshots": []})
        created = datetime.fromtimestamp(int(v.get("create_time") or 0), timezone.utc)
        rec.update({"posted": created.isoformat(timespec="minutes"), "title": v.get("title") or "",
                    "share_url": v.get("share_url")})
        age_h = (now - created).total_seconds() / 3600
        snap = {"at": now.isoformat(timespec="minutes"), "age_h": round(age_h, 1),
                "views": int(v.get("view_count") or 0), "likes": int(v.get("like_count") or 0),
                "comments": int(v.get("comment_count") or 0), "shares": int(v.get("share_count") or 0)}
        rec["latest"] = snap
        if age_h <= KEEP_SNAPSHOTS_H or not rec["snapshots"]:
            rec["snapshots"] = [s for s in rec["snapshots"] if s["at"][:10] != today] + [snap]
        if rec.get("format") is None:
            i = match_post(v, drafts, taken)
            if i is not None:
                p = drafts[i]
                rec.update({"post_key": _key(p), "format": p.get("format"), "draft_title": p.get("title"),
                            "draft_date": p.get("date")})
                taken.add(rec["post_key"])
    stats["updated"] = now.isoformat(timespec="minutes")
    return stats


def views_at(rec: dict, age_h: float = SCORE_AGE_H) -> float | None:
    """Views when the post was `age_h` hours old (interpolated); None while it's younger."""
    latest = rec.get("latest")
    if not latest or latest["age_h"] < age_h:
        return None
    snaps = sorted(rec.get("snapshots", []), key=lambda s: s["age_h"])
    before = [s for s in snaps if s["age_h"] <= age_h]
    after = [s for s in snaps if s["age_h"] >= age_h]
    if before and after:
        a, b = before[-1], after[0]
        if b["age_h"] == a["age_h"]:
            return float(a["views"])
        t = (age_h - a["age_h"]) / (b["age_h"] - a["age_h"])
        return a["views"] + t * (b["views"] - a["views"])
    return float((after or [latest])[0]["views"])


def scored(stats: dict) -> list[dict]:
    """Matched posts old enough to score, each with its views at 3 days and ratio to the median."""
    rows = []
    for rec in stats.get("videos", {}).values():
        v = views_at(rec)
        if rec.get("format") and v is not None:
            rows.append({"format": rec["format"], "title": rec.get("draft_title") or rec.get("title"),
                         "posted": rec["posted"], "views72": v, "views": rec["latest"]["views"],
                         "url": rec.get("share_url")})
    rows.sort(key=lambda r: r["posted"])
    base = median([r["views72"] for r in rows[-30:]]) if rows else 0
    for r in rows:
        r["ratio"] = r["views72"] / base if base else 1.0
    return rows


def format_weights(stats: dict, recent_posts: int = 40) -> dict[str, float]:
    """Each format's multiplier: the median ratio of its last scored posts, kept within WEIGHT_RANGE.
    Formats with fewer than MIN_POSTS scored posts aren't in the result (they keep weight 1)."""
    by: dict[str, list[float]] = {}
    for r in scored(stats)[-recent_posts:]:
        by.setdefault(r["format"], []).append(r["ratio"])
    lo, hi = WEIGHT_RANGE
    return {f: min(hi, max(lo, median(rs))) for f, rs in by.items() if len(rs) >= MIN_POSTS}


def shares(rotation: list[str], weights: dict[str, float]) -> dict[str, float]:
    """How often each format should run: its share of the rotation times its weight, with a floor."""
    names = list(dict.fromkeys(rotation))
    raw = {n: rotation.count(n) / len(rotation) * weights.get(n, 1.0) for n in names}
    total = sum(raw.values())
    out = {n: max(MIN_SHARE, v / total) for n, v in raw.items()}
    total = sum(out.values())
    return {n: v / total for n, v in out.items()}


def report(stats: dict, rotation: list[str]) -> str:
    rows = scored(stats)
    w = format_weights(stats)
    sh = shares(rotation, w)
    lines = [f"{len(rows)} posts scored (views at 3 days old).", "",
             f"{'format':11s} {'posts':>5s} {'median views':>13s} {'vs account':>10s} {'share now':>9s}"]
    for f in sorted(sh, key=lambda f: -sh[f]):
        fr = [r for r in rows if r["format"] == f]
        med = median([r["views72"] for r in fr]) if fr else None
        lines.append(f"{f:11s} {len(fr):5d} {('%d' % med) if med is not None else '-':>13s} "
                     f"{('x%.2f' % w[f]) if f in w else 'testing':>10s} {sh[f]:9.0%}")
    best = sorted(rows, key=lambda r: -r["ratio"])[:5]
    if best:
        lines += ["", "Best posts:"] + [f"  {r['views72']:.0f} views · {r['format']} · {r['title']}" for r in best]
    return "\n".join(lines)
