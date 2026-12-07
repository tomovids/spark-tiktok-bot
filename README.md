# Spark TikTok slideshow bot

Makes Pokémon TCG price slideshows in Spark's brand and sends them to the Spark TikTok account's
drafts at set times. Separate from the Measy bot. Setup: [SETUP.md](SETUP.md).

**Formats** (modelled on the top posts of @cardsheetapp, @pokecavesg and @bindra.app, Dec 2026):

| Format | What it is |
|---|---|
| `top20` | "Top 20 most expensive <set> cards (<month>)": countdown, recap grid |
| `binder` | "9 binder page ideas for every budget": themed 3x3 pages with page totals |
| `watch` | "10 cards climbing fast right now": biggest 7-day vs 30-day price climbs |

Every post ends with the Spark promo (`config.toml [promo]`).

**Data:** [TCGdex](https://tcgdex.dev) (free): every Scarlet & Violet and Mega Evolution card,
TCGplayer market prices (USD) and Cardmarket sale averages for trends, refreshed before each post.
Cards without a picture are never shown; a top 20 with a missing picture picks another set.

**Code:** `spark/tcg.py` data, `spark/render.py` drawing, `spark/slides.py` slide layouts,
`spark/formats.py` the formats, `spark/__main__.py` build/send, `spark/ticker.py` timing.
