from datetime import datetime, timedelta, timezone

import pytest

from spark import __main__ as m
from spark import formats, render, slides, ticker
from spark.formats import Post
from spark.tcg import Card


def card(**kw):
    base = dict(id="x-1", name="Mew", number="1", set_id="x", set_name="X", set_total=100, rarity="rgb rare",
                illustrator="", dex=[151], category="Pokemon", image="", release="", price=10.0, variant="holofoil",
                low=9.0, cm_avg1=10, cm_avg7=12, cm_avg30=10)
    base.update(kw)
    return Card(**base)


def test_hold_until_waits_for_the_time_but_never_over_an_hour():
    now = datetime(2026, 12, 8, 11, 30, tzinfo=timezone.utc)
    waited = []
    m.hold_until((now + timedelta(minutes=20)).isoformat(), now=now, sleep=waited.append)
    m.hold_until((now + timedelta(hours=5)).isoformat(), now=now, sleep=waited.append)
    m.hold_until((now - timedelta(minutes=5)).isoformat(), now=now, sleep=waited.append)
    m.hold_until(None, now=now, sleep=waited.append)
    assert waited == [1200, 3600]


def test_ticker_starts_the_bot_before_each_post_time():
    cfg = {"schedule": {"timezone": "Europe/London", "post_times": ["12:00", "18:00"], "build_ahead_minutes": 40}}
    start = datetime(2026, 12, 8, 6, 0, tzinfo=timezone.utc)
    got = ticker.moments(cfg, start, start + timedelta(hours=13))
    assert [f"{t:%H:%M}" for t in got] == ["11:20", "11:35", "17:20", "17:35"]


def test_rotation_skips_a_format_that_cant_be_made(monkeypatch):
    calls = []

    def fail(cfg, rng, recent, log=print):
        calls.append("watch")
        raise RuntimeError("not enough rising cards")

    def ok(name):
        def f(cfg, rng, recent, log=print, **kw):
            calls.append(name)
            return Post(name, "t", "c", [])
        return f
    monkeypatch.setattr(formats, "FORMATS", {"binder": ok("binder"), "top20": ok("top20"), "watch": fail})
    cfg = {"schedule": {"rotation": ["watch", "binder", "top20"]}}
    assert m.make_post(cfg, [], "seed").format == "binder"
    assert calls == ["watch", "binder"]
    sent = [{"status": "SEND_TO_USER_INBOX", "date": "2026-12-08"}]
    assert m.make_post(cfg, sent, "seed").format == "binder"         # rotation index 1 = binder


def test_no_blank_cards():
    assert render.has_image(card(image="")) is False
    with pytest.raises(Exception):
        render.card_image(card(image="https://assets.tcgdex.net/en/none/none/0"))


def test_rarity_names_and_trend():
    assert slides.rarity(card(rarity="rgb rare")) == "RGB Rare"
    assert slides.rarity(card(rarity="Special illustration rare")) == "Special Illustration Rare"
    assert round(card().trend30) == 20
    assert card(cm_avg30=None).trend30 is None
    assert card(number="132", set_total=128).secret


def test_money():
    assert render.money(4180.69) == "$4,181"
    assert render.money(62.36) == "$62.36"
    assert render.money(None) == "n/a"


def test_format_order_counts_test_drafts_and_never_repeats():
    from spark.__main__ import format_order
    rot = ["binder", "top20", "watch", "binder", "top20"]
    done = [{"format": f, "extra": True} for f in ["top20", "binder", "binder"]]
    assert format_order(rot, done)[0] == "watch"
    seq = []
    for _ in range(25):
        nxt = format_order(rot, done)[0]
        assert not done or nxt != done[-1]["format"]
        done.append({"format": nxt})
        seq.append(nxt)
    assert seq.count("binder") == seq.count("top20") == 10 and seq.count("watch") == 5


def test_overlap_only_counts_same_format_posts():
    from spark.__main__ import overlap
    from spark.formats import Post
    post = Post("binder", "t", "c", [], {"cards": ["a", "b", "c", "d"]})
    posts = [{"status": "SEND_TO_USER_INBOX", "format": "top20", "cards": ["a", "b", "c", "d"]},
             {"status": "SEND_TO_USER_INBOX", "format": "binder", "cards": ["a"]}]
    assert overlap(post, posts) == 0.25


def test_hook_avoids_recent_titles():
    import random
    from spark.formats import _hook
    recent = ["title:A", "title:B"]
    assert {_hook(random.Random(i), recent, ["A", "B", "C"]) for i in range(20)} == {"C"}


def test_stats_match_and_weights():
    from datetime import datetime, timezone
    from spark import stats
    posts = [{"status": "SEND_TO_USER_INBOX", "name": f"d{i}", "title": t, "format": f,
              "caption": "x", "sent_at": "2026-12-01T10:00:00+00:00"}
             for i, (t, f) in enumerate([("10 Pokémon cards dropping in price right now", "dip"),
                                         ("9 Pokémon binder page ideas for every budget", "binder")])]
    now = datetime(2026, 12, 10, tzinfo=timezone.utc)
    vids = [{"id": 1, "create_time": int(datetime(2026, 12, 1, 11, tzinfo=timezone.utc).timestamp()), "title": "10 Pokémon cards dropping in price right now 📉",
             "view_count": 9000}, {"id": 2, "create_time": int(datetime(2026, 12, 1, 12, tzinfo=timezone.utc).timestamp()),
             "title": "9 Pokémon binder page ideas for every budget", "view_count": 1000}]
    st = stats.update({}, {}, vids, posts, now=now)
    assert {v["format"] for v in st["videos"].values()} == {"dip", "binder"}
    assert stats.format_weights(st) == {}                     # one post each: still testing
    sh = stats.shares(["dip", "binder"], {"dip": 2.0, "binder": 0.5})
    assert sh["dip"] > 0.75 and sh["binder"] >= stats.MIN_SHARE


def test_every_format_is_in_the_rotation():
    import tomllib
    from spark import formats
    rot = tomllib.load(open("config.toml", "rb"))["schedule"]["rotation"]
    assert set(rot) == set(formats.FORMATS)


def test_posts_since_counts_posts_after_the_key():
    from spark.formats import _posts_since
    recent = ["sets", "title:a", "watch", "title:b", "dip", "title:c"]
    assert _posts_since(recent, "sets") == 3 and _posts_since(recent, "dip") == 1
    assert _posts_since(recent, "binder") > 1000
