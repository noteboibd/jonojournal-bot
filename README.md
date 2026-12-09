# বাংলা নিউজ বট: Automatic Bangla news for Instagram

Every hour, 24/7, 365 days a year, posts a 2-image news carousel in **your** branding.

## Two modes

| | **FREE mode** (`gnews`, default) | **AI mode** (`claude`) |
|---|---|---|
| News comes from | National outlets' headlines via Google News (Prothom Alo, Jugantor, Kaler Kantho, Samakal, BBC Bangla, Daily Star, Jago News ...) | Claude searches the web |
| Fact-check | Posts only stories reported by **2+ different outlets** in the last 12 hours | Claude checks 2+ independent sources |
| Text | Original outlet's headline, credited | Claude writes its own headline, key points, 80-180 word caption |
| Slide 2 | "যাচাই করা খবর": which outlets reported it | "মূল তথ্য": 3-4 key facts |
| Monthly cost | **$0** | about $180-360 (Claude API) |
| Needs | nothing extra | `ANTHROPIC_API_KEY` |

Switch with the GitHub variable `SOURCE_MODE` (`gnews` or `claude`).

```
GitHub Actions (every hour, free server)
  1. Pick a category for this hour        -> bot/config.py SCHEDULE (24 slots)
  2. Collect latest news                  -> bot/gnews.py  (or bot/news_agent.py in AI mode)
  3. Keep only stories from 2+ outlets, not older than 12 h, not posted before
     (if this hour's category has none, try the other categories; if nothing, skip the hour)
  4. Draw 2 images in your branding       -> bot/render.py
  5. Post as a carousel on Instagram      -> bot/instagram.py
  6. Save to history (no repeat stories)  -> state/history.json
```

## Look: "newspaper page" template (default, `TEMPLATE=paper`)

- **Slide 1:** blue header bar with your brand name/logo and category, date, big headline with the
  key words in blue, credit line (`@handle | Source: … | Image: …`), one-line summary, the news photo
  with a "Swipe »" button, and an optional sponsor banner at the bottom.
- **Slide 2:** credit + headline, the story in 2-3 short justified paragraphs, the optional sponsor
  banner after the first paragraph, and a "follow us" bar.
- **Caption:** teaser line, "বিস্তারিত পড়ুন পরের স্লাইডে 👉", "Follow @handle for more!", sources with link, hashtags.

How the story is made in the free (gnews) mode:
1. Google News picks a story that 2+ outlets reported.
2. The bot finds the original article and reads its photo and text.
3. **With `ANTHROPIC_API_KEY`:** Claude rewrites it in your own words (new headline, which words to
   highlight, summary, paragraphs, caption). No web search, so it is cheap (see Costs).
   **Without a key:** the original headline is used and slide 2 lists the outlets' headlines.
   The article text is never posted word for word: that would be copyright infringement.

**Your branding (জনজার্নাল):** the default palette is the Bangladesh flag in a light version:

| Setting | Default | Used for |
|---|---|---|
| `BRAND_NAME` | `জনজার্নাল` | name in the header (followed by a red dot) |
| `BRAND_TAGLINE` | `জানার আনন্দে।` | slogan under the name, in the slide 2 footer and caption |
| `BRAND_GREEN` | `#006A4E` (flag green) | brand name, category pill, menu icon, footer text |
| `BRAND_RED` | `#F42A41` (flag red) | red dot, thin accent lines (lightened), swipe button |
| `HIGHLIGHT_COLOR` | `#E0384A` (soft flag red) | highlighted headline words |
| `HEADER_COLOR` | `#DCF1E7` (light green) | header and footer bars |
| `PAGE_COLOR` | `#F7FCF9` (very light mint) | card background |

Optional files: your logo at `brand/logo.png` (transparent PNG, wide; replaces the text name) and a
sponsor banner at `brand/ad.png` (wide, e.g. 1080x110). Set `BRAND_HANDLE` to your Instagram @handle.
`TEMPLATE=dark` switches back to the dark card design.

---

## Setup (one time, about 1 hour)

### ধাপ ১: Instagram account
1. Create the Instagram account and switch it to a **Professional account (Business)**:
   Settings → Account type and tools → Switch to professional account.
2. Create a **Facebook Page** for the news brand and link the Instagram account to it
   (Page settings → Linked accounts → Instagram).

### ধাপ ২: Meta developer app and a permanent token
1. Go to <https://developers.facebook.com> → My Apps → Create App → type **Business**.
2. Add the product **Instagram** (Instagram API with Facebook Login).
3. In **Meta Business Suite → Business settings → Users → System users**, create a system user
   (Admin), assign it your Facebook Page and Instagram account, then **Generate token** for your app with
   permissions: `instagram_basic`, `instagram_content_publish`, `pages_show_list`,
   `pages_read_engagement`, `business_management`. Choose expiry **Never**.
   This is your `IG_ACCESS_TOKEN`.
4. Find your Instagram user id: open in a browser
   `https://graph.facebook.com/v23.0/me/accounts?fields=instagram_business_account&access_token=YOUR_TOKEN`
   The `instagram_business_account.id` value is your `IG_USER_ID`.

### ধাপ ৩: (AI mode only) Claude API key
Skip this for the free mode. For AI mode: create a key at <https://platform.claude.com>
(Settings → API keys) and add billing credit. This is `ANTHROPIC_API_KEY`.
Note: a Claude.ai monthly subscription (Pro/Max) does **not** include API usage; the API is billed separately.

### ধাপ ৪: GitHub
1. Create a **public** GitHub repository and upload this folder.
   (Public is needed because Instagram downloads the images from the `ig-images` branch.
   Only the current hour's images are kept there.)
2. Repository → Settings → Secrets and variables → Actions:
   - **Secrets**: `IG_USER_ID`, `IG_ACCESS_TOKEN` (and `ANTHROPIC_API_KEY` for AI mode only)
   - **Variables**: `BRAND_NAME` (default `জনজার্নাল`), `BRAND_HANDLE` (default `@jonojournal`),
     optional `SOURCE_MODE` (`gnews` default) and `MIN_SOURCES` (`2` default)
3. Settings → Actions → General → Workflow permissions → **Read and write**.
4. Actions tab → "Hourly Bangla news post" → **Run workflow** to test once.
   Then it runs by itself every hour.

**Test first without posting:** leave out `IG_USER_ID` / `IG_ACCESS_TOKEN`. The bot then runs a
**dry run**: it researches and draws the images, and you can download them from the run's
"post-images" artifact, but nothing is posted.

---

## Run on your own computer

```bash
pip install -r requirements.txt     # Linux: also  sudo apt install libraqm0
python -m bot.main demo              # draw sample images into posts/demo/ (no API needed)
python -m bot.main check             # test that the Google News feeds work
python -m bot.main generate sports   # collect + images for one category (free mode)
python -m bot.main publish           # posts if IG_* are set, otherwise dry run
```

## Settings (`bot/config.py` or environment variables)

| Setting | Default | Meaning |
|---|---|---|
| `SCHEDULE` | 24 slots | which category runs at each hour (Dhaka time) |
| `CATEGORIES` | 10 | label, colour, search hint of each category |
| `CLAUDE_MODEL` | `claude-opus-5-5` | model doing research and writing |
| `CLAUDE_EFFORT` | `high` | how carefully it checks (low / medium / high) |
| `MAX_SEARCHES` | 10 | web searches allowed per post |

## Costs (estimate)
- **Free mode: $0/month.** GitHub Actions is free for public repos, Google News RSS and the
  Instagram API are free (Instagram's limit is far above 24 posts/day).
- **Free mode + AI rewrite** (`ANTHROPIC_API_KEY` set): about $0.05 per post with the default model
  (`claude-opus-5-5`), about **$35/month** for 24 posts a day. With `REWRITE_MODEL=claude-haiku-5-5`
  it is about $0.001 per post (under $1/month), but check that the Bangla quality is good enough for you.
- AI mode (`SOURCE_MODE=claude`) uses Claude with web search: roughly **$0.25–0.50 per post**, so about **$6–12 per day / $180–360
  per month** for 24 posts. Check the real numbers on your Claude Console usage page after a day.
  To cut cost, set the variable `CLAUDE_EFFORT=medium` or `MAX_SEARCHES=6`, or use a cheaper model
  (`CLAUDE_MODEL=claude-sonnet-5-5`), and compare the quality first.

## Important notes
- **Fact-checking is automated, not perfect.** The bot only posts when 2+ outlets report the story
  (AI mode: and the model reports high confidence); otherwise it skips the hour.
- **News photos belong to the outlets.** The bot credits them ("Image: <outlet>"), as many news pages
  do, but an outlet can still report a post for copyright and Instagram may remove it or warn the
  account. To avoid that risk, set `USE_SOURCE_PHOTOS=false`: the photo area then shows a
  category colour panel with your brand.
- Without the AI rewrite, the original outlet's headline is used (credited).
  Still, check the page every day, and correct or delete any wrong post quickly.
  For sensitive topics (politics, religion, violence, elections) consider a human review step.
- Images are text cards made from scratch, not copied news photos, to avoid copyright problems.
  Captions are written fresh with sources credited, not copied articles.
- GitHub may run the hourly schedule a few minutes late at busy times. That's normal.
- Instagram allows at most 5 hashtags per post; the bot keeps the first 5.
- If a post fails (e.g. token expired), the Actions tab shows a red ❌ run with the error;
  GitHub emails you about failed runs.
