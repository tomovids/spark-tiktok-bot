"""Spark TikTok slideshow bot.

    python -m spark sample [--format F] [--set me05]                       build one post into out/sample
    python -m spark build [--force] [--again] [--format F]               build the drafts that are due
    python -m spark send                                                 send them to the TikTok inbox
    python -m spark stats                                                read views; the format mix follows them
    python -m spark authorize | newkey | status

Completely separate from the Measy bot: its own repo, TikTok account, login and schedule.
"""
from __future__ import annotations

import argparse
import json
import os
import random
import secrets as pysecrets
import sys
import time
import tomllib
import webbrowser
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from . import formats, notify, stats, tokens
from . import render as R
from .tiktok import POSTED, SENT, TikTok, TikTokError, wait_for_urls

ROOT = Path(__file__).resolve().parent.parent
HISTORY = ROOT / "state" / "history.json"
MANIFEST = ROOT / "built.json"
SITE = ROOT / "site"
DONE = {SENT, POSTED}
MAX_HOLD_MIN = 60


def log(msg: str) -> None:
    print(msg, flush=True)


def load_config() -> dict:
    with open(ROOT / "config.toml", "rb") as f:
        return tomllib.load(f)


def load_dotenv() -> None:
    p = ROOT / ".env"
    if p.exists():
        for line in p.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip())


def secret(name: str) -> str:
    v = os.environ.get(name, "").strip()
    if not v:
        raise SystemExit(f"Missing {name}: put it in .env (on your PC) or the repo's GitHub secrets.")
    return v


def github_output(**values) -> None:
    path = os.environ.get("GITHUB_OUTPUT")
    if path:
        with open(path, "a", encoding="utf-8") as f:
            for k, v in values.items():
                f.write(f"{k}={v}\n")


# ---- history ----------------------------------------------------------------------------------

def load_history() -> list[dict]:
    if HISTORY.exists():
        return json.loads(HISTORY.read_text(encoding="utf-8")).get("posts", [])
    return []


def save_history(posts: list[dict]) -> None:
    HISTORY.parent.mkdir(parents=True, exist_ok=True)
    HISTORY.write_text(json.dumps({"posts": posts}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def sent(posts: list[dict]) -> list[dict]:
    return [p for p in posts if p.get("status") in DONE]


def recent_keys(posts: list[dict], card_posts: int = 28) -> list[str]:
    """What the formats must not repeat: each post's key and themes, its title, and the cards of the
    last `card_posts` posts (two weeks at two a day) as "card:<id>"."""
    out = []
    done = sent(posts)
    for i, p in enumerate(done):
        out.append(p.get("key", ""))
        out += p.get("themes") or []
        out.append(f"title:{p.get('title', '')}")
        if i >= len(done) - card_posts:
            out += [f"card:{c}" for c in p.get("cards") or []]
    return out


def overlap(post, posts: list[dict], window: int = 14) -> float:
    """Share of this post's cards already shown by the same kind of post in the last week (a
    card can fairly appear in a top 20 and on a binder page, but not in two binder posts)."""
    mine = set(post.meta.get("cards") or [])
    seen = {c for p in sent(posts)[-window:] if p.get("format") == post.format for c in p.get("cards") or []}
    return len(mine & seen) / len(mine) if mine else 0.0


MAX_OVERLAP = 0.35      # a post may reuse at most about a third of its cards from the last two weeks


# ---- building ---------------------------------------------------------------------------------

def format_order(rotation: list[str], done: list[dict], window: int = 20,
                 weights: dict[str, float] | None = None) -> list[str]:
    """Formats best-first. Every sent post counts (test drafts too): the format furthest behind its
    share goes first (its share of the rotation, scaled by how well its posts do on the account:
    stats.py), ties go to the one used least recently, and the format of the last post goes last so
    the account never gets the same kind twice in a row."""
    share = stats.shares(rotation, weights or {})
    recent = [p.get("format") for p in done][-window:]
    total = len(recent) + 1

    def last_used(n: str) -> int:
        return max((i for i, f in enumerate(recent) if f == n), default=-1)

    def behind(n: str) -> float:
        return share[n] * total - recent.count(n)

    order = sorted(share, key=lambda n: (-behind(n), last_used(n)))
    if recent and len(order) > 1 and order[0] == recent[-1]:
        order.append(order.pop(0))
    return order


def make_post(cfg: dict, posts: list[dict], seed: str, fmt: str | None = None, set_id: str | None = None):
    """The format furthest behind in the rotation (or `fmt`); a format that can't be made today is
    skipped. If a post mostly repeats cards from the same kind of post in the last week, it's
    made again (3 tries) and the freshest one is used."""
    weights = stats.format_weights(stats.load())
    if weights and not fmt:
        log("Format results so far: " + ", ".join(f"{k} x{v:.2f}" for k, v in sorted(weights.items())))
    order = [fmt] if fmt else format_order(cfg["schedule"]["rotation"], sent(posts), weights=weights)
    rng = random.Random(seed)
    recent = recent_keys(posts)
    last = None
    for name in dict.fromkeys(order):
        kw = {"set_id": set_id} if name == "top20" and set_id else {}
        best = None
        for attempt in range(3):
            try:
                log(f"Making a '{name}' post..." + (f" (try {attempt + 1})" if attempt else ""))
                post = formats.FORMATS[name](cfg, rng, recent, log=log, **kw)
            except RuntimeError as e:
                log(f"  can't make '{name}' today: {e}")
                last = e
                break
            share = overlap(post, posts)
            if best is None or share < best[0]:
                best = (share, post)
            if share <= MAX_OVERLAP:
                break
            log(f"  {share:.0%} of its cards were in this week's '{name}' post; making it again")
        if best:
            return best[1]
    raise RuntimeError(f"No format could be made: {last}")


def stage(post, folder: Path) -> list[str]:
    """Saves the slides into site/p/<folder>/ and returns their paths relative to site/."""
    rel = []
    for i, im in enumerate(post.slides, 1):
        path = R.save(im, SITE / "p" / folder / f"{i:02d}.jpg")
        rel.append(path.relative_to(SITE).as_posix())
    return rel


def times(cfg: dict) -> list[tuple[int, int]]:
    return [tuple(map(int, t.split(":"))) for t in cfg["schedule"]["post_times"]]


def cmd_build(args, cfg) -> int:
    github_output(built="false")
    posts = load_history()
    tz = ZoneInfo(cfg["schedule"]["timezone"])
    now = datetime.now(tz)
    today = now.date()
    ts = times(cfg)
    ahead = timedelta(minutes=cfg["schedule"].get("build_ahead_minutes", 40))
    if not tokens.TOKEN_FILE.exists() and not args.preview:
        log("TikTok isn't connected yet (run `python -m spark authorize`, see SETUP.md). Nothing to do.")
        return 0

    def at(i: int) -> datetime:
        return datetime(today.year, today.month, today.day, *ts[i], tzinfo=tz)

    done = len([p for p in sent(posts) if p["date"] == today.isoformat() and not p.get("extra")])
    if args.again:
        slots = [None]
    else:
        due = len([i for i in range(len(ts)) if args.force or now >= at(i) - ahead])
        start = cfg["schedule"].get("schedule_from")
        if start and today.isoformat() < start and not args.force:
            due = 0
        slots = list(range(done, due))
    if not slots:
        nxt = f"{ts[done][0]:02d}:{ts[done][1]:02d}" if done < len(ts) else None
        log(f"It's {now:%H:%M}. " + (f"The {nxt} draft is built {ahead.seconds // 60} min before it."
                                     if nxt else f"All {len(ts)} of today's drafts were sent."))
        return 0
    built = []
    for i in slots:
        name = f"{today.isoformat()}-{i + 1}" if i is not None else f"{today.isoformat()}-{now:%H%M%S}"
        post = make_post(cfg, posts, seed=name, fmt=args.format)
        urls = stage(post, Path(name))
        entry = {"date": today.isoformat(), "slot": i, "name": name, "format": post.format,
                 "title": post.title[:90], "caption": post.caption, "slides": urls,
                 "key": post.meta.get("key"), "themes": post.meta.get("themes") or [],
                 "cards": post.meta.get("cards") or [], "extra": i is None}
        if i is not None:
            entry["send_at"] = at(i).astimezone(timezone.utc).isoformat()
        built.append(entry)
        posts.append({**entry, "status": SENT})    # in memory: the next post this run won't repeat it
        log(f"Built '{post.title}' ({len(urls)} slides) in site/p/{name}")
    MANIFEST.write_text(json.dumps(built, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    github_output(built="true")
    return 0


# ---- sending ----------------------------------------------------------------------------------

def hold_until(send_at: str | None, now=None, sleep=time.sleep) -> None:
    """Waits until the draft's time so it lands in the inbox AT its time (never more than an hour)."""
    if not send_at:
        return
    now = now or datetime.now(timezone.utc)
    wait = (datetime.fromisoformat(send_at) - now).total_seconds()
    if wait > 0:
        wait = min(wait, MAX_HOLD_MIN * 60)
        log(f"Ready; holding it until its time ({wait / 60:.0f} min).")
        sleep(wait)


def cmd_send(args, cfg) -> int:
    if not MANIFEST.exists():
        log("Nothing built.")
        return 0
    built = sorted(json.loads(MANIFEST.read_text(encoding="utf-8")), key=lambda e: e.get("send_at") or "")
    key = secret("TOKEN_KEY")
    tt = TikTok(secret("TIKTOK_CLIENT_KEY"), secret("TIKTOK_CLIENT_SECRET"))
    base = cfg["tiktok"]["pages_base_url"].rstrip("/") + "/"
    posts = load_history()
    who = cfg["account"].get("handle") or cfg["account"]["name"]
    failed = 0
    for e in built:
        hold_until(e.get("send_at"))
        urls = [base + s for s in e["slides"]]
        record = {k: v for k, v in e.items() if k != "slides"}
        record["urls"] = urls
        record["sent_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
        when = (datetime.fromisoformat(e["send_at"]).astimezone(ZoneInfo(cfg["schedule"]["timezone"]))
                .strftime("%H:%M") if e.get("send_at") else "test")
        try:
            wait_for_urls(urls, log=log)
            login = tt.refresh(tokens.load(key))
            tokens.save(login, key)
            days_left = (login["refresh_expires_at"] - time.time()) / 86400
            if days_left < 30:
                log(f"Heads up: the TikTok login runs out in {days_left:.0f} days. Run authorize again soon.")
            pid = tt.send_photo_draft(login["access_token"], urls, e["title"], e["caption"], False, log)
            record["publish_id"] = pid
            record["status"] = tt.wait_until_sent(login["access_token"], pid, log=log)
            log(f"In the {who} inbox: {e['title']}")
            notify.send(f"Spark: {when} draft is in the inbox",
                        f"{e['title']}\n\nOpen TikTok on {who}, add a trending sound and post it.",
                        tags="white_check_mark", log=log)
        except (TikTokError, tokens.TokenError) as err:
            record["status"] = "FAILED"
            record["error"] = str(err)
            failed += 1
            log(f"FAILED: {err}")
            notify.send(f"Spark: {when} draft FAILED", str(err)[:500], tags="warning", priority="high", log=log)
        posts.append(record)
        save_history(posts)
    return 1 if failed else 0


# ---- setup ------------------------------------------------------------------------------------

def cmd_stats(args, cfg) -> int:
    """Reads the account's posts and their views, matches them to the drafts, saves state/stats.json
    and prints how each format is doing (the format mix follows it)."""
    key = secret("TOKEN_KEY")
    tt = TikTok(secret("TIKTOK_CLIENT_KEY"), secret("TIKTOK_CLIENT_SECRET"))
    login = tt.refresh(tokens.load(key))
    tokens.save(login, key)
    account = tt.account_stats(login["access_token"])
    videos = tt.videos(login["access_token"])
    st = stats.update(stats.load(), account, videos, load_history())
    stats.save(st)
    matched = sum(1 for v in st["videos"].values() if v.get("format"))
    log(f"{len(videos)} public posts, {matched} matched to drafts. "
        f"Followers: {account.get('follower_count')}, likes: {account.get('likes_count')}.")
    log("")
    log(stats.report(st, cfg["schedule"]["rotation"]))
    return 0


def cmd_authorize(args, cfg) -> int:
    t = cfg["tiktok"]
    key = secret("TOKEN_KEY")
    tt = TikTok(secret("TIKTOK_CLIENT_KEY"), secret("TIKTOK_CLIENT_SECRET"))
    url = tt.authorize_url(t["redirect_uri"], t["scopes"], pysecrets.token_urlsafe(12))
    log("Opening TikTok in your browser. Log in as the SPARK TikTok account and approve access.")
    log("(If the browser is logged in to another TikTok account, e.g. a Measy one, log out of it first.)")
    log(f"If nothing opens, go to:\n{url}\n")
    webbrowser.open(url)
    code = input("Paste the code shown on the page here: ").strip()
    login = tt.exchange_code(code, t["redirect_uri"])
    try:
        name = tt.display_name(login["access_token"])
        log(f"Connected as: {name}")
        if input("Is this the Spark account? [y/n] ").strip().lower() not in ("y", "yes"):
            log("Not saved. Log in to TikTok as the Spark account and run authorize again.")
            return 1
    except TikTokError as e:
        log(f"(Couldn't read the account name: {e})")
    tokens.save(login, key)
    log("Saved (encrypted). Now: git add state/tiktok_token.enc && git commit -m \"TikTok login\" && git push")
    return 0


def cmd_connect(args, cfg) -> int:
    """Finishes the TikTok login on GitHub (.github/workflows/connect.yml), where the app's keys are:
    swaps the one-time code from the login page for the login and saves it encrypted."""
    t = cfg["tiktok"]
    tt = TikTok(secret("TIKTOK_CLIENT_KEY"), secret("TIKTOK_CLIENT_SECRET"))
    login = tt.exchange_code(args.code, t["redirect_uri"])
    name = ""
    try:
        name = tt.display_name(login["access_token"])
    except TikTokError as e:
        log(f"(Couldn't read the account name: {e})")
    want = cfg["account"].get("display_name", "")
    log(f"Connected as: {name or '(no name)'}")
    if want and name and want.lower() not in name.lower():
        log(f"That isn't {want}: not saved. Log in to TikTok as the Spark account and try again.")
        return 1
    tokens.save(login, secret("TOKEN_KEY"))
    log("Saved the login (encrypted) to state/tiktok_token.enc.")
    return 0


def authorize_url(cfg: dict, client_key: str) -> str:
    t = cfg["tiktok"]
    return TikTok(client_key, "").authorize_url(t["redirect_uri"], t["scopes"], pysecrets.token_urlsafe(12))


def cmd_sample(args, cfg) -> int:
    from PIL import Image
    post = make_post(cfg, load_history(), seed=args.seed or str(time.time()), fmt=args.format, set_id=args.set)
    out = ROOT / "out" / "sample" / post.format
    for i, im in enumerate(post.slides, 1):
        R.save(im, out / f"{i:02d}.jpg")
    (out / "caption.txt").write_text(post.title + "\n\n" + post.caption + "\n", encoding="utf-8")
    thumbs = [im.convert("RGB").resize((270, 480)) for im in post.slides]
    cols = 7
    sheet = Image.new("RGB", (cols * 278, ((len(thumbs) + cols - 1) // cols) * 488), (0, 0, 0))
    for i, im in enumerate(thumbs):
        sheet.paste(im, ((i % cols) * 278, (i // cols) * 488))
    sheet.save(out / "sheet.jpg", quality=88)
    log(f"{len(post.slides)} slides in {out}\n\n{post.title}\n\n{post.caption}")
    return 0


def cmd_status(args, cfg) -> int:
    for p in load_history()[-args.n:]:
        log(f"{p['date']} {p.get('format', ''):7} {p.get('status', ''):20} {p.get('title', '')}")
    return 0


def main(argv=None) -> int:
    load_dotenv()
    ap = argparse.ArgumentParser(prog="spark")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("sample")
    s.add_argument("--format", choices=list(formats.FORMATS))
    s.add_argument("--set", help="top20 only: a set id like me05")
    s.add_argument("--seed")
    b = sub.add_parser("build")
    b.add_argument("--force", action="store_true", help="build all of today's drafts now")
    b.add_argument("--again", action="store_true", help="one extra test draft")
    b.add_argument("--preview", action="store_true", help="build even without a TikTok login")
    b.add_argument("--format", choices=list(formats.FORMATS))
    sub.add_parser("send")
    sub.add_parser("stats")
    sub.add_parser("authorize")
    cn = sub.add_parser("connect")
    cn.add_argument("--code", required=True)
    sub.add_parser("newkey")
    st = sub.add_parser("status")
    st.add_argument("-n", type=int, default=20)
    args = ap.parse_args(argv)
    cfg = load_config()
    if args.cmd == "newkey":
        log(tokens.new_key())
        return 0
    return {"sample": cmd_sample, "build": cmd_build, "send": cmd_send, "authorize": cmd_authorize,
            "connect": cmd_connect, "stats": cmd_stats,
            "status": cmd_status}[args.cmd](args, cfg)


if __name__ == "__main__":
    sys.exit(main())
