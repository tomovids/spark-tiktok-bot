# Setting up the Spark TikTok bot

This bot is completely separate from the Measy bot: its own repo (tomovids/spark-tiktok-bot), its own
TikTok app and its own TikTok account. Commands are run in PowerShell from this folder
(`C:\Users\tomob\Desktop\spark-slide-bot`).

Already done for you: the repo, GitHub Pages, the `TOKEN_KEY` secret (also in your local `.env`) and the
`NTFY_TOPIC` secret for phone notifications.

## 1. Create the TikTok app (developers.tiktok.com)

1. Log in at <https://developers.tiktok.com/> → **Manage apps → Connect an app**. Name it *Spark Slideshow Bot*,
   icon: `brand/spark-app-icon-v2-1024.png`.
2. Category: e.g. *Entertainment*. Description: "Sends Spark's Pokémon TCG price slideshows to our own TikTok
   drafts, ready for us to add a sound and post."
3. Terms of Service: `https://tomovids.github.io/spark-tiktok-bot/terms.html`
   Privacy Policy: `https://tomovids.github.io/spark-tiktok-bot/privacy.html`
4. Platform **Web**, website `https://tomovids.github.io/spark-tiktok-bot/`.
5. Add products **Login Kit** (Redirect URI `https://tomovids.github.io/spark-tiktok-bot/auth.html`) and
   **Content Posting API** (leave Direct Post off). Scopes: `user.info.basic`, `video.upload`.

## 2. Let TikTok trust the slide address

1. In the app: Content Posting API → **URL properties** → add the URL prefix
   `https://tomovids.github.io/spark-tiktok-bot/`.
2. TikTok gives you a small `.txt` file. Put it in this folder's `site\` folder, then:

   ```
   git add site; git commit -m "TikTok verification file"; git push
   ```

3. After a minute or two, press **Verify** in TikTok.

## 3. Sandbox, the Spark account and the keys

1. Switch the app to **Sandbox**, then **Target users → Add** the new Spark TikTok account.
2. Put the **Client key** and **Client secret** in `.env` (after `TIKTOK_CLIENT_KEY=` and
   `TIKTOK_CLIENT_SECRET=`), and on GitHub:

   ```
   gh secret set TIKTOK_CLIENT_KEY -R tomovids/spark-tiktok-bot
   gh secret set TIKTOK_CLIENT_SECRET -R tomovids/spark-tiktok-bot
   ```

## 4. Log in once, as the Spark account

Log out of any other TikTok account in your browser first (a Measy account, for example), then:

```
.\.venv\Scripts\python.exe -m spark authorize
git add state/tiktok_token.enc; git commit -m "TikTok login"; git push
```

## 5. Turn it on

The ticker is switched off until TikTok is connected. Switch it on and start it:

```
gh workflow enable ticker.yml -R tomovids/spark-tiktok-bot
gh workflow run ticker.yml -R tomovids/spark-tiktok-bot
```

From then on drafts land in the Spark account's
TikTok inbox at the times in `config.toml` (`post_times`), with a phone notification each time.
Open the draft, add a trending sound and post.

A test draft any time: **Actions → Daily Spark draft → Run workflow**, tick *again*.

## Phone notifications

Install the free **ntfy** app and subscribe to the topic in the `NTFY_TOPIC` secret (it's also in
`.env`). This is a different topic from the Measy one.

## Try it on your PC

```
.\.venv\Scripts\python.exe -m spark sample --format top20     # or binder / watch; --set me05 for a set
```

The slides go into `out\sample\<format>\` with `sheet.jpg` (all slides at once) and `caption.txt`.
