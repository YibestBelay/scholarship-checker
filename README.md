# Daily scholarship checker

Every morning at 08:00 (Addis Ababa time) this reads the **Scholarships Corner** Telegram
channel and website. It checks each new post against your profile and sends you a short
Telegram message:

- **✅ Worth checking:** in Europe or North America, with no obvious blocker found.
- **❔ Have a look:** unclear, or a short event rather than a study place.
- **⏭ Skipped:** with the reason, for example a summer programme for current students, another
  nationality, a country list without Ethiopia, an age limit, women only, a paid conference,
  or a guide.

It runs free on GitHub Actions and needs no payment card. The rules only read the post text,
so they can be wrong. Send the ✅ posts to Claude for a check against the official pages.

## Set up (about 15 minutes)

### 1. Create your Telegram bot
1. In Telegram, open **@BotFather**, send `/newbot`, and choose a name and a username.
2. BotFather replies with a **token** (it looks like `123456789:AAH...`). Treat it like a
   password: never paste it into a file or a chat.
3. Open your new bot and send it any message, for example `hi`.
4. In a browser, open `https://api.telegram.org/bot<TOKEN>/getUpdates`, replacing `<TOKEN>`
   with your token. Find `"chat":{"id":` followed by a number. That number is your
   **chat ID**.

### 2. Put this folder on GitHub as a private repository
1. Sign in at github.com with a **personal** account and create a new **private** repository
   called `scholarship-checker`, with no README.
2. Upload this folder. With git:
   ```
   cd "D:\me file\scholarship-checker"
   git init -b main
   git config user.name "Your Name"
   git config user.email "your-personal-email@example.com"
   git add .
   git commit -m "Daily scholarship checker"
   git remote add origin https://github.com/<your-username>/scholarship-checker.git
   git push -u origin main
   ```
   Without git, drag all files and folders onto the repository page, including the hidden
   `.github` folder.

### 3. Add the two secrets
In the repository, go to **Settings → Secrets and variables → Actions → New repository
secret** and add:
- `TELEGRAM_BOT_TOKEN`: the token from BotFather
- `TELEGRAM_CHAT_ID`: the number from `getUpdates`

### 4. Test it
Go to **Actions → Daily scholarship check → Run workflow**. A message should arrive within
about two minutes. The first run lists everything currently on the channel (about 40
posts); after that you only get new posts.

## Changing it
- **Rules:** edit the word lists in `rules.py`, then run the tests:
  `python -m unittest discover -s tests -t .`
- **More sources:** add public Telegram channel usernames or RSS feed links in `config.json`.
- **Your details:** `config.json` holds only your birth year and month (for age limits) and
  your nationality. Never put a token, passport number or phone number in any file here.
- **Try without sending:** `python checker.py --dry-run` prints the message and saves nothing.
- **Skip the current backlog:** `python checker.py --mark-all-seen` remembers every visible
  post without sending a message. Commit `state/seen.json` afterwards.

## Where things are
- `reports/YYYY-MM-DD.md`: a full record of each day, including skipped posts and their
  reasons.
- `state/seen.json`: the posts already reported, so nothing is sent twice.

## If something breaks
- **A run fails:** GitHub emails you. If none of the sources can be read, the run fails on
  purpose so you hear about it.
- **One source fails:** the Telegram message ends with a **Problems reading the sources**
  section.
- **The "Save what was seen" step fails with a permission error:** go to **Settings → Actions
  → General → Workflow permissions** and choose **Read and write permissions**.
- **The daily schedule stops:** re-enable the workflow in the **Actions** tab.

## Privacy
Keep the repository **private**: the reports show which opportunities you're looking at. The
bot token and chat ID live only in GitHub's encrypted secrets.
