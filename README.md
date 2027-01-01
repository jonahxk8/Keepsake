# Keepsake — a private memory keeper for two

Keepsake is a Discord bot for a private server with just two people.
One of you cannot save photos to your phone, so photos live in
Discord instead. Keepsake keeps them organised, searchable, and
backed up — without any setup beyond one command.

Name the application **Keepsake** in the Developer Portal.
Everywhere in the code, logs and replies it is Keepsake.

## What it does — twenty-six things, plus v10

`,` works as the prefix for every command below — `,vault list`,
`,help`, and so on. Slash commands work too.

**1. Memory Vault**
Every photo posted in #memories is saved automatically — who posted
it, when, what the caption said, and a link back to the message.
Photos are grouped by month (`2026-12`).

- `/vault add [photo] [caption] [message link]` — add a photo: tap the
  `photo` option to pick from your camera roll, or paste a message link
- `/vault list [month]` — see one month, e.g. `/vault list 2026-12`
- `/vault search <word>` — search captions, names and dates
- Prefix: `,vault`, `,vault 2026-12`, `,vault search beach`,
  `,vault add <message link> [caption]` (camera-roll picking is slash-only)

Camera-roll photos: on `/vault add`, `/home add`, `/pets add`,
`/sunset add`, `/outfit add`, `/cook done` and `/letter write`, tap
the `photo` option and pick from your camera roll. If you also paste
a message link, the picked photo wins. Keepsake re-posts the photo
into the right channel and saves it against that message, so it
stays findable after Discord attachment links expire. Photos must
be images (png/jpg/gif/webp) up to 25 MB.

**2. Photo Journal**
Add a note to any photo.

- `/journal add <note> [message link]` — no link means the most recent saved photo
- `/journal view <message link>` — see the notes on a photo
- Prefix: reply to a photo with `,journal your note`, or `,journal view <link>`

To copy a message link on a phone: hold the photo message,
tap Share, then Copy Message Link.

**3. Safe Keeper**
Find, count, and download what is saved.

- `/find <word or date>` — e.g. `/find beach`, `/find 2026-12`, `/find 2026-12-02`
- `/backup` — how many photos, notes and letters are saved
- `/backup full` — a full backup zip of everything (owner only)
- `/backup list` / `/backup restore` — list backups, restore one
  with a confirmation button (owner only)
- `/export [month]` — downloads that month as a .txt list and a .json file
- Prefix: `,find`, `,backup`, `,backup full`, `,export`

**4. Private Letters**
A sealed letter only the two of you can open.

- `/letter write <text> [photo] [photo link]` — posts a sealed letter with
  an Open button; `photo` picks from your camera roll
- `/letters` — list sealed and opened letters
- Prefix: `,letter <text>`, `,letters`

Opening a letter edits the sealed message in place to show the
full letter, and the Open button goes away — it stays in the
channel forever. Anyone else who taps Open gets "This letter is not
for you."

**5. Date Night**
You both enter ideas, the bot picks one at random — but only once
you both entered at least one. If only one of you entered, pick
says it is waiting for the other person. After a pick, the round
clears so you can start a new one. Past picks are saved.

- `/datenight add <idea>` — enter one idea (add as many as you like)
- `/datenight list` — see both people's ideas
- `/datenight pick` — pick one at random from both people's ideas
- Prefix: `,datenight add <idea>`, `,datenight list`, `,datenight pick`

**6. Movie Night**
Same as date night, for movies — plus a rating after you watch it.

- `/movienight add <title>` — enter one movie
- `/movienight list` — see both people's movies
- `/movienight pick` — pick one at random, only once you both entered
- `/movienight rate <1-5> [note]` — rate the movie that was picked
- Prefix: `,movienight add <title>`, `,movienight list`, `,movienight pick`, `,movienight rate <1-5> [note]`

**7. Love Notes**
One short line each — text or voice. Text notes are one line,
under 280 characters. Voice notes are saved, not transcribed:
post a voice message in #notes and the bot saves the audio
link, or reply to a voice message with `,lovenote` (add words
after it to use them as a caption).

- `/lovenote add <text>` — save a one-line love note
- `/lovenote list` — see recent love notes, text or voice, with a link to play the voice ones
- Prefix: `,lovenote <text>`, `,lovenote list`, reply to a voice message with `,lovenote`

**8. Cook Together**
Same both-entered pick as date night and movie night, for dishes.
You both enter a dish, the bot picks one at random, you both cook
it at the same time, then attach your photo to the dish.

- `/cook add <dish>` — enter one dish (add as many as you like)
- `/cook list` — see both people's dishes
- `/cook pick` — pick one at random, only once you both entered
- `/cook done [photo] [message link]` — attach your cooked-it photo
  (camera roll, link, or reply to the photo)
- Prefix: `,cook add <dish>`, `,cook list`, `,cook pick`, `,cook done [link]`

**9. Reading Hour**
A timer, then a favourite line each. Start it, read, and when the
time is up the bot pings you both in the channel. Then you each
share one line — with `/reading line <text>`, or just by typing it
in the channel after the ping. Both lines are saved together as
one entry. The timer is an in-memory wait: if the bot restarts
while one is running, an expired timer is cleared, a still-running
one resumes.

- `/reading start [minutes] [book]` — start the timer (30 minutes by default, 1–180)
- `/reading line <text>` — share your favourite line when the timer rings
- `/reading list` — see past reading hours
- `/reading cancel` — stop a running timer
- Prefix: `,reading start [minutes] [book]`, `,reading line <text>`, `,reading list`, `,reading cancel`

**10. Future Home**
Its own board, separate from the Memory Vault. Post a photo in
#home and it is saved there — a picture of a kitchen, a
house, a room you like. It never mixes with the Vault.

- `/home add [photo] [caption] [message link]` — add a photo from your
  camera roll, or paste a message link
- `/home list` — see the board
- `/home search <word>` — search it
- Prefix: `,home`, `,home search <word>`

**11. Cozy with Pets**
Pet photos, kept on their own. Three ways to save one: post a
photo in #pets, react 🐾 to a photo in #memories, or use the
command with a photo link and your pet's name.

- `/pets add [photo] [message link] [pet name]` — save a photo as a pet
  memory; `photo` picks from your camera roll
- `/pets list` — see your pet photos
- Prefix: `,pets add [link] [name]`, `,pets list`

**12. Sunset for Two**
One sunset photo each, per day, side by side. Add yours, and the
day shows "waiting for the other person" until she adds hers —
a half pair is never shown as complete.

- `/sunset add [photo] [message link] [place]` — save your sunset photo
  for today; `photo` picks from your camera roll
- `/sunset today` — see today's pair
- `/sunset list` — see past sunset days
- Prefix: `,sunset add [link] [place]`, `,sunset today`, `,sunset list`

**13. Favourite Verse**
Share a verse and one line about it. The bot waits until both of
you shared, then saves the pair together.

- `/verse add <reference> <line>` — e.g. `/verse add 2:152 Remember Me, and I will remember you`
- `/verse list` — see past verse pairs
- Prefix: `,verse add 2:152 your line`, `,verse list`

**14. Dua for Each Other**
A sealed dua, like a sealed letter — but only the person it was
written for can open it. The person who wrote it cannot open it.
Opening one edits the sealed message in place to show the full dua,
and the Open button goes away — it stays in the channel forever.

- `/dua add <text>` — write a short dua for the other person
- `/dua list` — how many you sent and received, without showing the sealed words
- Prefix: `,dua <text>`, `,dua list`

**15. Matching Outfits**
One outfit photo each, per day, side by side. Same pair rule as
sunsets: with only one photo it says "waiting for the other
person" — a half pair is never shown as complete.

- `/outfit add [photo] [message link]` — save your outfit photo for
  today; `photo` picks from your camera roll
- `/outfit today` — see today's pair
- `/outfit list` — see past outfit days
- Prefix: `,outfit add [link]`, `,outfit today`, `,outfit list`

**16. Pray Together**
Agree a time to pray together and the bot pings you both at that
time. The time is in your own city time if you set your city with
/adhan set first, otherwise UTC.

- `/pray set <time>` — e.g. `/pray set 19:30` or `/pray set 7:30pm`
- `/pray list` — see your agreed times
- `/pray cancel [time]` — cancel one time, or all of them
- Prefix: `,pray set 19:30`, `,pray list`, `,pray cancel [time]`

**17. Adhan — prayer times in your own city**
You live in different cities, so each of you sets your own city
and the bot pings each of you at the right time for where you
are. Times come from the free Aladhan API
(`api.aladhan.com/v1/timingsByCity`, no key needed), fetched once
a day per city. A background check runs every minute. Railway
runs on UTC, so the bot uses the timezone Aladhan returns for
your city — it never assumes server time is your time. If the
API is down, it says so plainly and does not guess times. The
ping goes to the channel **and to your DMs**, so you get the
reminder either way. If your DMs are closed, the channel ping
still works — a closed DM never breaks the reminder. The same
goes for the `/pray` agreed-time ping: channel and DMs both.

- `/adhan set <city> <country> [method]`
- `/adhan today` — both people's prayer times for today, side by side
- `/adhan next` — the next prayer for each of you
- `/adhan methods` — the calculation methods (ISNA, method 2, is the default — it fits the US)
- `/adhan off` — stop the pings for you
- Prefix: `,adhan set <city>, <country>`, `,adhan today`, `,adhan next`, `,adhan methods`, `,adhan off`

**18. Dua List**
A shared list of duas, separate from the sealed duas above. Post
a dua in #duas and it is saved automatically. Mark it
answered when Allah answers it.

- `/duas list` — see the shared list
- `/duas search <word>` — search it
- `/duas answered <message link>` — mark a dua as answered
- Prefix: `,duas list`, `,duas search <word>`, `,duas answered <link>`

**19. Allah's Names**
The 99 Names, in order, built into the bot — no API needed. One
Name at a time, never a bulk dump. Each of you shares what it
means to you, and the Name is marked learned when both of you
shared.

- `/names today` — the next Name and what it means
- `/names learn <name> <what it means to you>` — share your reflection on today's Name
- `/names list` — the Names you learned together, out of 99
- Prefix: `,names today`, `,names learn Ar-Rahman | what it means to you`, `,names list`

**20. Nikah Deen Prep — every 2 weeks**
One deen goal for the next 14 days. You cannot set a new goal
until the 14 days are up or you cancel it. Both of you have to
mark it done for it to count as complete.

- `/nikahprep set <goal>` — e.g. `/nikahprep set pray Fajr on time together`
- `/nikahprep check` — the goal and how many days are left
- `/nikahprep done` — mark your part done
- `/nikahprep cancel` — cancel the running goal
- Prefix: `,nikahprep set <goal>`, `,nikahprep check`, `,nikahprep done`, `,nikahprep cancel`

**21. Surah Challenge**
Memorise a short surah together. Surah names are whatever you
type — nothing is hard-coded. Update your progress as you learn
verses, and mark it done when you memorised it. Both of you have
to mark it done to complete the challenge.

- `/surah challenge <surah>` — e.g. `/surah challenge Al-Ikhlas`
- `/surah progress <verses>` — how many verses you learned so far
- `/surah done` — mark it memorised
- `/surah list` — past challenges
- Prefix: `,surah challenge <surah>`, `,surah progress <verses>`, `,surah done`, `,surah list`

**22. Quran — the whole Quran, from Quran.com**
Everything is fetched on demand from the official Quran.com API v4
(`api.quran.com`, no key needed) — the bot never embeds the Quran
text itself. Only surah names and verse counts live in the bot, as
metadata, so it can check a reference without a network call.
Answers are cached in `data/quran_cache.json` (verses for 30 days,
search results for a day, a random verse never). When Quran.com
does not answer, the bot says so plainly and never invents text.

- `/quran verse 2:152` — one ayah: Arabic, transliteration and translation, with a listen link
- `/quran surah 36` — read a surah, five verses at a time (add a page number for more)
- `/quran search mercy` — search the Quran by word
- `/quran random` — a random ayah
- `/quran juz 1` — read a juz, five verses at a time
- `/quran page 1` — read a Mushaf page, five verses at a time
- `/quran audio 2:152 [reciter]` — a listen link for one ayah
- `/quran tafsir 2:152 [ibn-kathir|maarif]` — a short tafsir excerpt (Ibn Kathir Abridged by default)
- `/quran words 2:152` — one ayah, word by word, with each word's meaning
- `/quran info 36` — a surah's background: name, period of revelation, subject and theme
- `/quran daily` — today's verse, the same one for both of you
- `/quran translation <name>` — set the translation (Saheeh International is the default)
- `/quran translations` — the translations the bot can use
- `/quran reciter <name>` — set the reciter for audio (blank lists them)
- `/quran join` — the bot joins the voice channel you are in
- `/quran recite <surah> [from ayah] [to ayah]` — recite a surah (or part of it) in your voice channel, with a live player: current ayah, Arabic with the word being recited underlined, English translation under it, pause/play, next, stop and volume buttons
- `/quran pause` — pause, run it again to resume (prefix: `,quran pause` / `,quran resume`)
- `/quran now` — what is reciting right now
- `/quran volume <0-150>` — recitation volume (blank to see it)
- `/quran stop` — stop the recitation, stay in the voice channel
- `/quran leave` — leave the voice channel
- Prefix: `,quran join`, `,quran recite 36`, `,quran pause`, `,quran resume`, `,quran volume 80`, `,quran now`, `,quran stop`, `,quran leave`
- `/quran bookmark 2:152 [note]` — save a verse to return to
- `/quran bookmarks` — your saved verses
- `/quran unbookmark 2:152` — remove a saved verse
- `/quran plan [start]` — Quran in a Month: one juz a day for 30 days
- Prefix: `,quran verse 2:152`, `,quran surah 36`, `,quran search mercy`, and so on — one `,quran` command with the same words after it

It ties into what you already have: `/verse add` tells you to read
the verse with `/quran verse`, and starting a `/surah challenge`
tells you to read the surah with `/quran surah`.

What Quran.com has that the bot does NOT copy, and why:

- **The web reader itself** — the Mushaf page view with Uthmani
  script, fonts and themes is a website, not a chat. In Discord
  the closest thing is the paginated verses above, plus a link to
  the same ayah on quran.com in every reply.
- **Account bookmarks, notes and highlights** — those live in a
  quran.com account and have no public API. The bot's own
  `/quran bookmark` saves verses locally instead.
- **Reading plans (Quran in a Year) and reflections/articles**
  ("Understand the Quran") — also account/site features with no
  public API. The bot's `/quran plan` is its own simple version:
  one juz a day for 30 days. Surah background comes from
  `/quran info` instead of the articles.
- **Word-by-word audio and Tajweed colouring** — Discord cannot
  play word audio inline or colour Arabic text. `/quran words`
  gives the same words, transliterations and meanings as text,
  and `/quran audio` gives the full ayah to listen to.

What the bot does use from Quran.com: all 114 surahs with names,
Arabic names, verse counts, revelation place and meaning; all
6236 ayahs in Uthmani text; transliteration; translations
(Saheeh International, Yusuf Ali, Pickthall, Abdel Haleem,
T. Usmani, Al-Hilali & Khan); tafsir (Ibn Kathir Abridged,
Ma'arif al-Qur'an); audio from 13 reciters (incl. Yasser Al-Dosari via everyayah.com); word-by-word
translation and transliteration; juz, hizb, ruku, manzil and
Mushaf page numbers for every ayah; and search across the whole
Quran.

**23. Photo Pot**
One command draws a random photo challenge from the 500-ideas
list, category 4 "Photos & memories" (items 151–200, 50 ideas —
photo your shoes, your breakfast, a bird, a mosque, your prayer
mat, and so on). Both of you have to do it before the next draw.

- `/photo-pot` — draw one photo challenge at random
- `/pot status` — see both pots: what is open, who did it, how many you finished
- Prefix: `,photo-pot`, `,pot status`

**24. Game Pot**
One command draws a random game for two from the 500-ideas list,
category 6 "Fun & games for two" (items 251–300, 50 ideas — two
truths and a lie, 20 questions, Islamic trivia, hangman, Wordle
together, and so on). Both of you have to do it before the next draw.

- `/game-pot` — draw one game at random
- Prefix: `,game-pot`

How a pot works: the draw picks at random with no repeats until
all 50 are done, then it reshuffles and starts again. Only one
challenge per pot can be open at a time — drawing again says
"finish this one first". To do a challenge, react ✅ to the
challenge message, or reply to it (for photos, replying with the
photo counts). It only counts as done when **both** of you did it:
one person done alone never completes it. When both are done the
bot says so and the pot is free for the next draw. `/backup`
counts how many pot challenges you finished together.

**25. Paged help**
`/help` (or `,help`) opens on the category list, with
only a menu to pick a category — no Prev / Next on the first
view. Pick a category and flip through its pages (10 commands
per page) with Prev / Next; Next past the last page wraps back
to the first, and Prev before the first wraps to the last. The
categories, in order, are: Memories, Couple, Deen, Quran,
Letters & notes, Setup & help. Every command is on exactly one
page. Each help shows only the form it was opened with:
`,help` shows only `,` commands,
`/help` only slash commands. In `,help`, Setup & help is only
shown to the server owner — anyone else simply does not see it.
The buttons keep working after a restart — the pager reads
where it is back from the message itself.

**26. Voice recitation — the bot joins your voice channel**
`/quran join`, then `/quran recite 36` (or a range, e.g.
`/quran recite 36 1 10`). The bot plays the recitation audio
ayah by ayah, in order, with the reciter set by
`/quran reciter`, and posts a live player message: the current
ayah in Arabic with the word being recited underlined so you
can follow along, the English translation under it, and
pause/play, next, stop and volume buttons. Word timing comes
from Quran.com's real per-word segments where the reciter has
them (Yasser Al-Dosari included); for a reciter without them
(Mohamed al-Tablawi) it is estimated from the audio length, so
the underline is close rather than exact. Volume is 0–150%
(buttons or `/quran volume 80`) and is remembered. One
recitation at a time — starting a new one stops the old one.
`/quran stop` stops the recitation and stays in the channel;
`/quran leave` leaves; `/quran pause` (again to resume) and
`/quran now` do what they say. When it ends, the player turns
into a plain finished note with the buttons off. When the
last ayah finishes, the bot says so in the channel and leaves
after a few idle minutes; it also leaves shortly after being
left alone in voice. If it does not have
Connect and Speak in the voice channel, it says so plainly
instead of crashing.

Voice needs **PyNaCl** and **davey** (Discord's DAVE voice
encryption; both in `requirements.txt`), an **ffmpeg** binary
and the **opus** library. On Railway both come from `nixpacks.toml`, which adds
ffmpeg and libopus to the image — nothing else to set up, but
the first live voice test is the real check that it works (see
below). The bot also needs the **Voice States** intent on, and
the invite needs **Connect** and **Speak** — see Permissions.

First live voice test, on your phone: join a voice channel in
your server, run `/quran join`, then `/quran recite 36 1 3`.
You should hear the first three ayahs of Ya-Sin. Then
`/quran stop` (the recitation stops, the bot stays) and
`/quran leave` (the bot leaves). If it does not join, check
you are inside a voice channel when you run it, check the
invite has Connect and Speak (re-invite if the bot was
added before voice), and that Voice States is on in the
Developer Portal. If it still fails, the full error is in
the Railway logs now — the bot prints it there instead of
swallowing it.

**If joining says RuntimeError:** the message in Discord now
names the cause. If it says "PyNaCl library is not
installed", the Railway build did not install PyNaCl — that
happened on v9.1 even though `requirements.txt` lists it, so
`nixpacks.toml` now has an explicit `[phases.install]` step
that installs the requirements and then PyNaCl itself (the
provider's default install step is no longer trusted to do
it). The fix is a fresh deploy from the GitHub push —
Deployments → Redeploy does NOT rebuild the image, so it will
not pick up the missing package; push the new version to
GitHub (or start a fresh deploy from the repo) and check the
Deployments build log shows PyNaCl being installed. The bot
also prints one line at startup in the Railway logs —
"Voice ready: ffmpeg=yes opus=yes nacl=yes" — which shows
directly whether ffmpeg, opus and PyNaCl are on the host, and
when nacl is missing it now says why, e.g.
"nacl=no (No module named 'nacl')".

**27. Search everything — plain words (v10)**
`/search first sunset`, `/search pictures from December`,
`/search the day we cooked`, `,search tag:beach`. One search
across photos, journal, love notes, letters (metadata; sealed
text only matches for its author/recipient and is never quoted),
movies, date nights, cook, pets, sunsets, future home, verses,
Quran bookmarks and activities. Local only — SQLite FTS5 plus
fuzzy matching, no AI, no network. Results say why they matched
and page with Prev / Next.

**28. Timeline, stats, tags, links, important dates (v10)**
`/timeline` (month by month), `/timeline today` (on this day),
`/stats`, `/tag add <photo link> <tag>`, `/tag list`,
`/relate <link> <link>` to link two memories, and
`/anniversary add 2026-12-02 <label>` + `/anniversary list`.
Prefix forms work too: `,timeline`, `,stats`, `,tag list`.

**29. Real backups (v10)**
`/backup full` zips every store plus a database snapshot with
checksums, keeps the newest 14 on the volume (configurable), and
attaches the zip when it fits. A daily backup runs automatically.
`/backup restore` validates checksums, asks for confirmation, and
takes a safety snapshot of current data first. Owner only.

**30. Health (v10)**
`/health` (owner only): Discord, database, storage, auth mode,
background tasks, voice deps, backups, metrics.
`/health export:true` also attaches the latest metrics snapshot
file (snapshots are written hourly under `DATA_DIR/metrics/`,
rotated, no private data). There is no Prometheus server — that
would need a web process Keepsake deliberately does not run.

**31. Guided onboarding (v10.2)**
`/onboard` (or `,onboard`): a button tour — what Keepsake is,
privacy, channel status, authorizing the second member, first
photo, search, backups. Progress is saved per person, so it
resumes where you left off, even after a restart.

**32. Reminders (v10.2)**
`/remind add <text> <when> [repeat] [who] [timezone]` — `in 2h`,
`tomorrow 9am`, `19:30 PST`, `2026-01-01 09:00
America/Los_Angeles`; repeat daily/weekly; for you or both of
you. `/remind list`, `/remind cancel <id>`. Prefix:
`,remind add in 2h | call mum` (add `daily`/`weekly`/`both`
before the `|`), `,remind tz America/Los_Angeles` saves your
timezone. Reminders survive restarts and never fire twice.

Photo links no longer go stale: Discord's signed photo URLs
expire, so Keepsake re-fetches the original message for a fresh
link when showing/exporting, and falls back to the durable
message link — a dead link is never presented as working.

## v10 data layer, privacy and Railway

- **Zero new setup on Railway.** Same worker, same
  `DISCORD_TOKEN`, same Volume at `/data` with `DATA_DIR=/data`.
  Everything new lives under `DATA_DIR` (`keepsake.db`,
  `backups/`) so it survives redeploys on the volume.
- **Migration is automatic and safe.** On first v10 boot each
  JSON file is imported into SQLite (report in the logs);
  originals are never modified, re-runs are no-ops, and every
  save dual-writes the JSON mirror — rolling back to v9.2 code
  still reads current data. Corrupt JSON is never overwritten;
  the database mirror is served and the error is logged.
  Standalone: `DATA_DIR=/data python scripts/migrate.py`.
- **Optional allowlist.** Set `KEEPSAKE_USER_IDS` (the two of
  you) and `KEEPSAKE_OWNER_IDS` (backup/restore/health/setup) on
  Railway to lock Keepsake to specific people. Unset = original
  private-server behaviour, with sensitive actions owner-only.
  All optional variables are listed in `.env.example`; every one
  has a safe default.
- **Sealed content is access-controlled.** Only the author and
  recipient can open a sealed letter/dua; sealed bodies never
  appear in search results, logs, or exports for anyone else.
  There is no key to configure or keep.
- **Channel routing by ID (v10.2).** `/setup` saves channel ids;
  routing uses them after that, so renaming #memories etc. no
  longer breaks auto-indexing. Name lookup remains the fallback.
- **Paged queries + local vector search (v10.2).** List/search
  surfaces read one page via SQL `LIMIT/OFFSET` + count; stats
  and timeline use SQL aggregates. Unified search blends FTS5,
  fuzzy, date/category, and local TF-IDF vector similarity
  (stdlib only, no model, no network — not AI embeddings);
  results explain matches, e.g. “similar words: beach, picnic”.
  Sealed bodies are never in the vector index.
- **Rollback:** redeploy the previous commit. JSON files are
  current; `keepsake.db` and `backups/` are simply ignored by
  old code. If you later return to v10, changed JSON re-imports
  automatically.

First-boot log lines to expect:

```
Keepsake v10.2.2 starting (env=production, auth=..., db=sqlite, data=/data)
Migration memories: imported (N records, 0 invalid) original JSON untouched
Voice ready: ffmpeg=yes opus=yes nacl=yes
Synced N slash commands
Keepsake is online as ... in 1 server(s)
```


## Auto-setup — one command

```
/setup
```

or `,setup`. It creates a category **Our Memories** with:

- #memories — post photos here, they get saved automatically
- #journal — notes live here
- #letters — sealed letters are posted here
- #notes — voice messages posted here are saved as love notes
- #home — photos posted here go to the home board
- #pets — photos posted here are saved as pet memories
- #duas — duas posted here are saved to the shared dua list
- #deen — deen goals, nikah prep boards, surah, names, pray together
- #adhan — prayer times each morning, and a post at each prayer
- #quran — one ayah each morning, with the recitation attached
- #countdowns — your dates, counted down each morning

It reuses any of those that already exist, so running it twice is
safe. Older channel names (#love-notes, #future-home, #dua-list)
are renamed in place — same channel, nothing lost. No channel
IDs, no config file, no manual setup.

Keepsake is locked to the two of you. Nobody else can use it.
The owner can change the pair with `/lock`, or unlock with
`/lock reset`. `/repair` re-checks channels, permissions, the
lock and the daily posts, recreates anything missing, and says
plainly what is ok and what needs attention.

## Daily posts and the evening check-in

Times use your saved timezone (set by `/adhan set` or `/remind`),
or UTC until one is saved.

- #countdowns — 08:00, only when dates are saved. Pings you both
  at 7 days, 1 day, and on the day. Add dates with
  `/anniversary add`.
- #quran — 08:00, a random ayah (Arabic, transliteration,
  labelled translation, source Quran.com) with the recitation
  attached as an audio file. Recent ayahs are not repeated.
- #adhan — prayer times at 06:00 in each person's timezone, then
  a post at each prayer time for that person's city, pinging
  only them. Set your city with `/adhan set`.
- Daily memory — `/daily on` in any channel turns on an 08:00
  on-this-day post there. `/daily off`, `/daily status`.
- Change any of these with `/posts <countdowns|adhan|quran|daily-memory>
  <on|off|time|status> [HH:MM]`.

Every evening at 21:00 (your timezone) each of you gets one DM
listing what is still open today — nikah prep, each deen goal,
surah, pray together, duas, reminders — with done / not yet
buttons. No DM when nothing is open. `/checkin time HH:MM`,
`/checkin off`, `/checkin on`, `/checkin status`.

## Deen goals and nikah prep

These are separate. Nikah prep (`/nikahprep set|check|done|chart|cancel`)
is its own goal with its own board. Deen goals are general goals
you set yourselves, as many at once as you like:

- `/goal add <title> [days]` — start one (default 14 days)
- `/goal list` — nikah prep and deen goals, labelled separately
- `/goal done [which]` — mark today done
- `/goal chart [which]` — see the chart
- `/goal end [which]` — end it early

Each goal gets a live board in #deen: a day-by-day grid for both
of you, progress, percent, streaks, days left, and a chart image.
Evening check-in answers log onto the board the same day; no
reply by day end counts as missed, honestly. When the timeline
finishes the board becomes the final summary and stays as the
record. An existing nikah prep goal migrates onto its own board
without losing its timeline.

## Photos, letters, backups (v10.3)

- `/vault list`, `/vault search` and `/find` show the actual
  photo, one card at a time, with caption, date and who saved it.
- `/vault add` takes up to five photos at once (`photo` …
  `photo5`). Each is saved and reported on its own.
- Saving the same photo twice is caught by content hash: you get
  a plain warning with a link to the original, and it is not
  saved again.
- `/letter write ... open_on:2027-02-14` seals a letter until
  that date; the open button refuses before it.
- `/export album:true [month]` downloads the actual photo files
  for a month as a zip. Plain `/export` is unchanged.
- A full backup zip is DM'd to the owner once a week (monday
  09:00). `/backup weekly on|off` turns it on or off.

`/help` (or `,help`) lists everything, one category per
page, with buttons to move and a menu to jump to a category.
Errors are short and plain; guards and validation errors are only visible to you.

## What it does NOT do

No levelling, no moderation. It does not change or delete your photos. It indexes the photos
you post in #memories; the only re-posting is a camera-roll photo
you pick in a slash command, which it posts into the right
channel so the saved record stays durable.

## Embeds — same style as Wild

Copied from Wild (`guard-fix/scripts/src/wild/embeds.ts`):

- No colour set at all — the embed has no accent bar and blends into
  the chat. Do not add a colour back (not black, not dark grey).
- Plain title only, no emoji in titles, no footer, no timestamp.
- Small replies (confirmations, errors, one-line hints) are embeds
  too — the short text in the description of a colourless embed with
  no title. No plain-text replies anywhere.
- Lists show 10 at a time, with "Showing 10 of 23." when there are more
- Slash results stay in the channel: /vault list, /letters, /quran
  verse and every other result is a normal public message both of
  you can see, not a message only the person who ran it sees.
  Only guards and short errors stay private — the sealed
  letter/dua "not for you" replies, the run-inside-server guards,
  and validation errors like a bad month or a bad reference.

## Permissions — invite

Keepsake needs: Manage Channels (for /setup), View Channels,
Send Messages, Embed Links, Attach Files, Read Message History,
Add Reactions, Use Application Commands, Connect and Speak (for
`/quran join` and recitation in a voice channel).

Shortcut invite URL (replace `YOUR_CLIENT_ID` with the application's client ID):

```
https://discord.com/oauth2/authorize?client_id=YOUR_CLIENT_ID&scope=bot%20applications.commands&permissions=2150747216
```

The permissions integer is 2150747216 (Manage Channels, View
Channels, Send Messages, Embed Links, Attach Files, Read Message
History, Add Reactions, Use Application Commands, Connect
1048576 and Speak 2097152). An earlier version of this README
had the Connect/Speak bits wrong — if you invited with the old
number, re-invite with this one. **If the bot was
invited before voice was added, re-invite it with this URL** —
changing the number in the docs does not change what an already
invited bot can do.

Or use the portal's URL generator and tick those permissions,
with the `bot` and `applications.commands` scopes.

Intents to switch on in the Developer Portal, under Bot →
Privileged Gateway Intents:

- **Server Members Intent** — on
- **Message Content Intent** — on (needed for `,` commands and photo detection)

Plus, on the same Bot page (not privileged, just below):

- **Voice States Intent** — on (needed for `/quran join` and recitation — the bot has to see who is in a voice channel)

## Data — where photos are saved

Saved lists live in JSON files:

```
data/memories.json   — {"memories": [...]}
data/journal.json    — {"notes": [...]}
data/letters.json    — {"letters": [...]}
data/dates.json      — {"entries": {...}, "history": [...]}
data/movies.json     — {"entries": {...}, "history": [...]}
data/lovenotes.json  — {"notes": [...]}
data/cook.json       — {"entries": {...}, "history": [...]}
data/reading.json    — {"active": {...} | null, "history": [...]}
data/future_home.json — {"photos": [...]}
data/pets.json       — {"pets": [...]}
data/sunsets.json    — {"days": {"2026-12-02": {...}}}
data/quran.json      — {"translation_id": 20, "reciter_id": 1, "tafsir_id": 169, "bookmarks": [], "plan_start": null}
data/quran_cache.json — {"<api url>": {"fetched_at": "...", "data": {...}}} — cached Quran.com answers
data/pot.json        — {"photo": {"active": {...} | null, "remaining": [0..49], "history": [...]}, "game": {...}} — pot draws, one per pot
```

Cook entries clear after each pick; the pick (plus any cooked-it
photos) stays in `history`. Reading sessions save both lines
together in one history entry. Sunset days hold one photo per
person per day; adding again replaces your earlier one that day.

Date-night and movie-night entries clear after each pick; the pick
itself (plus any rating) stays in `history`. Love notes store the
text, or the audio link for voice notes — the audio itself stays
in Discord, it is never transcribed or downloaded.

Each memory stores the author, date, caption, attachment URL and
message jump link — not the photo file itself. The photos stay in
Discord; Keepsake stores the links to them.

**Railway warning: Railway's disk is wiped on every redeploy
unless you use a Volume.** Without a Volume, a redeploy can lose
the saved lists (the photos themselves are still in Discord, so
re-posting or re-running is possible, but the index is gone).
Mount a Volume — see the Railway section below.

Locally, the code creates `data/` if it is missing. Set `DATA_DIR`
to change where the files live.

## Phone-first setup (no computer)

You only need a phone. Every step is in a mobile browser — ask for
the desktop site when a button is hidden on mobile.

### 1. Developer Portal app — 5 lines

1. Open discord.com/developers/applications in your browser, tap New Application, name it **Keepsake**, tap Create.
2. Tap Bot on the left, tap Reset Token, copy the token somewhere safe. Discord shows it once.
3. On the same Bot page, under Privileged Gateway Intents, turn on **Server Members Intent** and **Message Content Intent**, and turn on **Voice States Intent** just below (needed for voice recitation), tap Save Changes.
4. Tap OAuth2 on the left, then URL Generator. Tick `bot` and `applications.commands`, tick the permissions listed above, copy the URL at the bottom.
5. Open that URL in a new tab, pick your private server, tap Authorise.

### 2. GitHub repo — 5 lines

1. Open github.com, sign in as **jonahxk8**, tap + then New repository.
2. Name it **keepsake**, leave it Public, tap Create repository.
3. On the empty repo page, tap "uploading an existing file".
4. Upload every file from this folder (bot.py, logic.py, requirements.txt, Procfile, railway.json, .python-version, runtime.txt, README.md, .env.example, .gitignore, tests/test_logic.py, tests/test_quran.py). Request the desktop site if the upload button is hidden.
5. Tap Commit changes. Check the file list shows bot.py at the top level, not inside a subfolder.

### 3. Railway deploy — 5 lines

1. Open railway.app, sign in, tap New Project, tap Deploy from GitHub repo, pick **keepsake**.
2. Railway will detect Python and start a deploy. Wait for it to finish once, even though it will crash without a token — that is expected.
3. Tap the service, tap Variables, tap New Variable, add the variables from the box below.
4. Tap Settings, scroll to Volumes, tap Add Volume, mount path `/data`. (This is what keeps your saved lists after a redeploy.)
5. Tap Deployments, tap Redeploy. When the log says "Keepsake is online", it is running.

**Railway variables — copy and paste these:**

```
DISCORD_TOKEN=<paste the token from step 1 here>
DATA_DIR=/data
```

Only `DISCORD_TOKEN` is a secret. Never put it in a file, a
message, or the repo. If it ever leaks, reset it in the Developer
Portal and update the Railway variable.

### 4. Invite — 1 line

1. Open the invite URL from the Permissions section above, pick your private server, tap Authorise. The bot appears offline until Railway is running.

### 5. Run /setup — 5 lines

1. In your private server, type `/setup` and send it.
2. Check the category **Our Memories** appears, with #memories, #journal, #letters, #notes, #home, #pets and #duas.
3. Post a photo in #memories with a caption, e.g. "beach day".
4. Type `/vault list` — your photo should be there.
5. Type `/backup` — it should say 1 photo saved.

### 6. Test each feature — 5 lines

1. Vault: `/vault search beach` finds the photo you just posted.
2. Journal: reply to that photo with `,journal our first beach day`, then `/journal view` with its message link.
3. Safe Keeper: `/find 2026-12` finds it by month; `/export` downloads the month.
4. Letters: `/letter write thinking of you` — tap Open on the sealed letter. It opens in the channel and stays there.
5. Date night: you add one idea with `/datenight add picnic`, she adds one with `/datenight add stargazing`, then `/datenight pick` — it picks one at random. Try `/datenight pick` with only one of you entered first: it says it is waiting.
6. Movie night: same flow with `/movienight add`, `/movienight pick`, then `/movienight rate 5 loved it`.
7. Love notes: `/lovenote add thinking of you`, then `/lovenote list`. Post a voice message in #notes and check `/lovenote list` again — it is saved with a link to play it.
8. Cook: `/cook add pasta`, she adds one, `/cook pick`, then `/cook done` with your photo's message link.
9. Reading: `/reading start 5` (5 minutes, to test), wait for the ping, then both share a line — one types it in the channel, one uses `/reading line`. Then `/reading list`.
10. Home: post a photo in #home, then `/home list`. Check `/vault list` does not show it.
11. Pets: react 🐾 to a photo in #memories, then `/pets list`.
12. Sunset: `/sunset add` with your sunset photo's message link, then `/sunset today` — it says waiting for the other person.
13. Help: `/help` shows the pages — try Next, Prev, and the jump menu, then `,help` too.
14. Quran: `/quran verse 2:152` shows the ayah in Arabic, transliteration and translation. Try `/quran random` and `/quran daily` too — and `/quran bookmark 2:152` then `/quran bookmarks`.
15. Pots: `/photo-pot` draws a photo challenge and `/game-pot` draws a game. React ✅ to the challenge (or reply to it) — it only counts as done when both of you did it. Check with `/pot status`.

## Railway — worker, not a website

- This is a **worker**: it connects to Discord and stays online. It serves no web page and needs no PORT.
- `Procfile` is `worker: python bot.py`. `railway.json` sets the start command to `python bot.py` with restart on failure and no healthcheck.
- Python is pinned by `.python-version` (3.12) and `runtime.txt` (python-3.12.0).
- `requirements.txt` pins `discord.py==2.7.1`.
- In Railway, deploy the service as a **Worker**. Do not add a domain, a PORT variable, or a healthcheck — there is nothing to check over HTTP.
- Data persistence is the Volume in step 3 above: mount at `/data`, set `DATA_DIR=/data`. The code reads `DATA_DIR` and creates the folder if it is missing. Without the Volume, `DATA_DIR` defaults to `data` and the lists are lost on redeploy.

## Files

```
keepsake/
  bot.py            — Discord bot (slash + , commands, auto-setup, letters, picks, love notes, cook, reading timer, home, pets, sunsets, verses, duas, outfits, pray, adhan, dua list, Names, nikah prep, surah challenges, Quran, photo pot, game pot, paged help)
  logic.py          — pure logic: months, search, journal, letters, picks, love notes, cook, reading timer, pets, sunsets, verses, duas, outfits, pray, adhan, dua list, Names, nikah prep, surah challenges, Quran, pots (tested offline)
  tests/test_logic.py — offline unit tests, no token needed
  tests/test_reading_timer.py — offline test for the reading timer task (mocked 0.05s timer)
  tests/test_new_features.py — offline tests for verses, duas, outfits, pray and Adhan (mocked Aladhan response, no live API)
  tests/test_deen_features.py — offline tests for the dua list, Allah's Names, nikah prep (mocked dates) and surah challenges
  tests/test_quran.py — offline tests for the Quran.com integration (mocked API responses copied from real ones, no live API)
  tests/test_pot.py — offline tests for the photo pot and game pot (draws, no-repeat, both-done rule, reshuffle)
  tests/test_help.py — offline tests for the `,` prefix and the paged help (coverage of all 99 slash commands, 10 per page, wrap-around, jump menu, setup hidden for non-owner in ,help, no / in ,help, recognised button ids, the one-argument callback rule)
  tests/test_voice.py — offline tests for voice recitation (range validation, audio URL building per ayah/reciter, join/leave/stop state machine, permission check, ffmpeg guard)
  tests/test_reminders.py — offline tests for the Adhan DM reminders (DM send, closed-DM failure, the adhan/pray loops call the DM helper)
  requirements.txt  — discord.py==2.7.1, PyNaCl==1.5.0 (voice encryption)
  nixpacks.toml     — Railway build config: adds ffmpeg and libopus for voice, and an explicit install step (requirements + PyNaCl) so the build cannot skip it
  Procfile          — worker: python bot.py
  railway.json      — Railway Nixpacks worker config
  .python-version   — 3.12
  runtime.txt       — python-3.12.0
  .env.example      — DISCORD_TOKEN and DATA_DIR, no real values
  .gitignore        — ignores data/, .env, __pycache__
  data/.gitkeep     — keeps the data folder in git (real data is never committed)
  README.md         — this file
```

## Commands — full list

| Command | What it does |
|---|---|
| `/setup` / `,setup` | Create #memories, #journal, #letters, #notes, #home, #pets, #duas |
| `/help` / `,help` | Paged help: category list first, then 10 commands per page (Setup only for the owner in `,help`) |
| `/vault add [photo] [caption] [link]` / `,vault add <link> [caption]` | Add a photo — camera roll on slash |
| `/vault list [month]` / `,vault [month]` | One month's photos |
| `/vault search <word>` / `,vault search <word>` | Search saved photos |
| `/journal add <note> [link]` / reply `,journal <note>` | Add a note to a photo |
| `/journal view <link>` / `,journal view <link>` | See notes on a photo |
| `/find <word or date>` / `,find <word or date>` | Find a saved photo |
| `/backup` / `,backup` | Counts of everything saved |
| `/backup full` / `,backup full` | Full backup zip of everything (owner only) |
| `/backup list` / `,backup list` | List full backups (owner only) |
| `/backup restore` / `,backup restore` | Restore a backup, with confirmation (owner only) |
| `/search <words>` / `,search <words>` | Search everything saved, in plain words |
| `/timeline [today]` / `,timeline [today]` | Month by month, or on this day |
| `/stats` / `,stats` | How much is saved, by kind |
| `/tag add <link> <tag>` / `,tag add <link> <tag>` | Tag a saved photo |
| `/tag list` / `,tag list` | Every tag used |
| `/relate <link> <link>` / `,relate <link> <link>` | Link two memories |
| `/anniversary add <date> <label>` / `,anniversary add <date> <label>` | Save an important date |
| `/anniversary list` / `,anniversary list` | Important dates |
| `/health [export]` / `,health [export]` | Bot, database, backups, metrics (owner only) |
| `/onboard` / `,onboard` | Guided tour, resumes where you left off |
| `/remind add <text> <when>` / `,remind add <when> \| <text>` | Set a reminder |
| `/remind list` / `,remind list` | Your reminders |
| `/remind cancel <id>` / `,remind cancel <id>` | Cancel a reminder |
| `/export [month]` / `,export [month]` | Download a month as .txt + .json |
| `/letter write <text> [photo] [photo link]` / `,letter <text>` | Send a sealed letter |
| `/letters` / `,letters` | List sealed and opened letters |
| `/datenight add <idea>` / `,datenight add <idea>` | Enter a date-night idea |
| `/datenight list` / `,datenight list` | See both people's ideas |
| `/datenight pick` / `,datenight pick` | Pick one at random (both must have entered) |
| `/movienight add <title>` / `,movienight add <title>` | Enter a movie |
| `/movienight list` / `,movienight list` | See both people's movies |
| `/movienight pick` / `,movienight pick` | Pick one at random (both must have entered) |
| `/movienight rate <1-5> [note]` / `,movienight rate <1-5> [note]` | Rate the picked movie |
| `/lovenote add <text>` / `,lovenote <text>` | Save a one-line love note |
| `/lovenote list` / `,lovenote list` | See recent love notes (text or voice) |
| `/cook add <dish>` / `,cook add <dish>` | Enter a dish to cook together |
| `/cook list` / `,cook list` | See both people's dishes |
| `/cook pick` / `,cook pick` | Pick a dish at random (both must have entered) |
| `/cook done [photo] [link]` / `,cook done [link]` | Attach your cooked-it photo — camera roll on slash |
| `/reading start [minutes] [book]` / `,reading start [minutes] [book]` | Start a reading timer (default 30 min) |
| `/reading line <text>` / `,reading line <text>` | Share your favourite line when it rings |
| `/reading list` / `,reading list` | See past reading hours |
| `/reading cancel` / `,reading cancel` | Stop a running timer |
| `/home add [photo] [caption] [link]` / `,home add <link> [caption]` | Add a future-home photo — camera roll on slash |
| `/home list` / `,home` | See the home board |
| `/home search <word>` / `,home search <word>` | Search the home board |
| `/pets add [photo] [link] [name]` / `,pets add [link] [name]` | Save a pet photo — camera roll on slash |
| `/pets list` / `,pets list` | See your pet photos |
| `/sunset add [photo] [link] [place]` / `,sunset add [link] [place]` | Save your sunset photo — camera roll on slash |
| `/sunset today` / `,sunset today` | See today's sunset pair |
| `/sunset list` / `,sunset list` | See past sunset days |
| `/verse add <reference> <line>` / `,verse add 2:152 <line>` | Share a verse + one line about it |
| `/verse list` / `,verse list` | See past verse pairs |
| `/dua add <text>` / `,dua <text>` | Sealed dua, only the other person can open it |
| `/dua list` / `,dua list` | Sent and received duas, no sealed words shown |
| `/outfit add [photo] [link]` / `,outfit add [link]` | Save your outfit photo — camera roll on slash |
| `/outfit today` / `,outfit today` | See today's outfit pair |
| `/outfit list` / `,outfit list` | See past outfit days |
| `/pray set <time>` / `,pray set <time>` | Agree a time to pray together |
| `/pray list` / `,pray list` | See agreed prayer times |
| `/pray cancel [time]` / `,pray cancel [time]` | Cancel one time, or all |
| `/adhan set <city> <country> [method]` / `,adhan set <city>, <country>` | Set your city for prayer times |
| `/adhan today` / `,adhan today` | Both people's prayer times today |
| `/adhan next` / `,adhan next` | The next prayer for each of you |
| `/adhan methods` / `,adhan methods` | Calculation methods (ISNA = 2, default) |
| `/adhan off` / `,adhan off` | Stop your prayer-time pings |
| `/duas list` / `,duas list` | See the shared dua list |
| `/duas search <word>` / `,duas search <word>` | Search the shared dua list |
| `/duas answered <link>` / `,duas answered <link>` | Mark a dua as answered |
| `/names today` / `,names today` | The next Name of Allah |
| `/names learn <name> <reflection>` / `,names learn <name> | <reflection>` | Share what today's Name means to you |
| `/names list` / `,names list` | Names you learned, out of 99 |
| `/nikahprep set <goal>` / `,nikahprep set <goal>` | Set one deen goal for 14 days |
| `/nikahprep check` / `,nikahprep check` | Goal + days left |
| `/nikahprep done` / `,nikahprep done` | Mark your part done (both to complete) |
| `/nikahprep cancel` / `,nikahprep cancel` | Cancel the running goal |
| `/surah challenge <surah>` / `,surah challenge <surah>` | Start memorising a surah together |
| `/surah progress <verses>` / `,surah progress <verses>` | Update verses learned |
| `/surah done` / `,surah done` | Mark it memorised (both to complete) |
| `/surah list` / `,surah list` | See past surah challenges |
| `/quran verse 2:152` / `,quran verse 2:152` | One ayah: Arabic, transliteration, translation |
| `/quran surah 36 [page]` / `,quran surah 36 [page]` | Read a surah, five verses at a time |
| `/quran search <word>` / `,quran search <word>` | Search the Quran |
| `/quran random` / `,quran random` | A random ayah |
| `/quran juz 1 [page]` / `,quran juz 1 [page]` | Read a juz, five verses at a time |
| `/quran page 1 [page]` / `,quran page 1 [page]` | Read a Mushaf page, five verses at a time |
| `/quran audio 2:152 [reciter]` / `,quran audio 2:152 [reciter]` | A listen link for one ayah |
| `/quran tafsir 2:152` / `,quran tafsir 2:152` | A short tafsir excerpt for one ayah |
| `/quran words 2:152` / `,quran words 2:152` | One ayah, word by word |
| `/quran info 36` / `,quran info 36` | A surah's background |
| `/quran daily` / `,quran daily` | Today's verse, the same for both of you |
| `/quran translation <name>` / `,quran translation <name>` | Set the translation |
| `/quran translations` / `,quran translations` | The translations the bot can use |
| `/quran reciter [name]` / `,quran reciter <name>` | Set the reciter for audio (slash blank lists them) |
| `/quran join` / `,quran join` | Join the voice channel you are in |
| `/quran recite <surah> [from] [to]` / `,quran recite <surah> [from] [to]` | Recite a surah in voice, live player with follow-along underline |
| `/quran pause` / `,quran pause` | Pause the recitation (slash: run again to resume) |
| `,quran resume` | Resume the recitation |
| `/quran now` / `,quran now` | What is reciting right now |
| `/quran volume [0-150]` / `,quran volume [0-150]` | Recitation volume |
| `/quran stop` / `,quran stop` | Stop the recitation, stay in the voice channel |
| `/quran leave` / `,quran leave` | Leave the voice channel |
| `/quran bookmark 2:152 [note]` / `,quran bookmark 2:152 [note]` | Save a verse to return to |
| `/quran bookmarks` / `,quran bookmarks` | Your saved verses |
| `/quran unbookmark 2:152` / `,quran unbookmark 2:152` | Remove a saved verse |
| `/quran plan [start]` / `,quran plan [start]` | Quran in a Month: one juz a day for 30 days |
| `/photo-pot` / `,photo-pot` | Draw a random photo challenge (both have to do it) |
| `/game-pot` / `,game-pot` | Draw a random game for two (both have to do it) |
| `/pot status` / `,pot status` | Both pots: what is open, who did it, how many finished |

## Tests

Offline, no token needed:

```
python -m unittest discover -s tests -v
python scripts/load_test.py   # mocked load test, 10k records
```

452 tests. See `docs/OVERHAUL_AUDIT.md` for the v10 audit and
`docs/PRODUCTION_READINESS.md` for the readiness gate with
measured load numbers and honest remaining limitations.

## Verified against

discord.py 2.7.1 docs (discordpy.readthedocs.io): `commands.Bot`
with `command_prefix=","`, `intents.message_content = True`,
`setup_hook` + `await bot.tree.sync()`, `@bot.tree.command`,
`app_commands.Group`, `interaction.response.send_message(...,
ephemeral=True)`, `discord.ui.View` with `timeout=None` and a
`custom_id` button for persistent views, and
`await bot.process_commands(message)` in `on_message`.
`discord.ext.tasks.loop(minutes=1)` for the Adhan minute check,
`urllib.request` in `asyncio.to_thread` for the Aladhan fetch
(no extra dependency — the timings response is parsed defensively
and a failed fetch never invents times).

Quran.com API v4 (api.quran.com, no key): `GET /chapters`,
`GET /verses/by_key/{key}`, `GET /verses/by_chapter/{n}`,
`GET /verses/by_juz/{n}`, `GET /verses/by_page/{n}`,
`GET /verses/random`, `GET /search`, `GET /chapters/{id}/info`,
`GET /resources/translations`, `GET /resources/tafsirs`,
`GET /resources/recitations` — all fetched live and verified on
2026-12-02, with `translations={id},57` (57 is the transliteration
resource), `fields=text_uthmani`, `audio={reciter id}`, and
`words=true&word_fields=text_uthmani,transliteration,translation`
for word-by-word. Audio URLs come back relative (e.g.
`AbdulBaset/Mujawwad/mp3/002152.mp3`) and are completed with the
`https://verses.quran.com/` base. Tafsir text is read from the
`tafsirs=<id>` parameter on a verse request, as the current docs
describe — that one fetch path could not be verified live from
here (the page fetcher was denied, 503), so the parser accepts
three response shapes and falls back to a quran.com link when no
text comes back. The ayah page URL pattern `quran.com/2/152` was
verified live. The Quran text itself is never embedded in the
code — only surah names and verse counts, as metadata.


## Changelog

- **v10.7.2** — SunnahSource wiring: the operator hadith key
  is for sunnahsource.org (base
  `https://sunnahsource.org/islamicapis/api/v1/`), not
  sunnah.com, so `/hadith get|search|random` and /ask cited
  hadith now try `hadith.php` there first (key in the
  `X-API-Key` header, never the URL; `SUNNAH_API_KEY` or
  `SUNNAHSOURCE_API_KEY`, optional `SUNNAHSOURCE_BASE_URL`)
  and fall back to islamic.app on any failure. Public docs
  confirm the endpoint + auth + sample shape but not action
  names, so the client tries the documented `.php?action=`
  pattern variants and never fabricates on a miss.

- **v10.7.1** — /ask live-failure fix: emotional/wellbeing
  domain (crying, overthinking/anxiety, sadness, grief,
  loneliness, stress, heartbreak, guilt, fear, low iman,
  motivation, sleep, patience, gratitude, self-worth) so
  personal questions are never routed to a ruling topic;
  generic words ("stop", "make") and short why/how questions
  can no longer force or inherit a topic; evidence renders as
  clean plain text (no code spans), long hadith truncate at
  sentence boundaries, and the References line matches the
  evidence actually displayed.
- **v10.7.0** — Keepsake's own Islam engine, flagship build, and
  a replay button, and English-letter follow-along (transliteration
  line plus the matching translation word underlined in sync
  with the Arabic). No AI providers, no LLM, no keys: a 206-entry
  curated cited knowledge pack (aqidah, Quran/hadith sciences,
  fiqh of worship/family/finance/food/dress, seerah, prophets,
  sahaba, history, akhlaq, dua, misconceptions/debate,
  comparative religion, modern issues), each with a direct
  detailed answer, live-verified citations, scholarly
  differences where real, and deeper detail on request.
  Understanding: Arabic-script questions, transliteration
  variants, slang and misspellings normalised; compound
  questions split and each part answered; comparisons answer
  both sides; follow-ups ("source?", "more detail", "what
  about…") persist across redeploys. Retrieval: multiple search
  formulations across Quran topics/search (AlQuran.cloud
  fallback), hadith across collections ranked sahih-first,
  duas, and tafsir for the top ayah on deep questions —
  relevance-filtered so loosely-related evidence never pollutes
  an answer, and only retrieved text is ever quoted. Player:
  **replay** button restarts the surah from ayah 1 mid-play,
  while paused, and from the finished message (which keeps
  replay enabled). Eval: 300+ scripted questions in
  tests/test_ask_eval.py.
- **v10.6.0** — hadith, duas, topics, ask. `/hadith random`,
  `/hadith search <words>`, `/hadith get <collection> <number>`
  (17 collections, grading shown, source labelled); daily hadith
  of the day plus morning/evening adhkar in #deen (toggle or
  retime with `/posts hadith|adhkar-morning|adhkar-evening`);
  `/dua find <occasion>` from Hisn al-Muslim (sealed `/dua add`
  unchanged; `,dua find` and `,adhkar` too); `/quran topic
  <theme>` ayahs on a theme (translations list folded into
  `/quran translation` blank). `/ask <question>`, `,ask`, or
  mention/reply to the bot in #deen: a retrieval-grounded Islam
  Q&A engine — curated cited answers for common questions and
  misconceptions, evidence retrieved live from Quran topics/
  search, hadith and duas, only retrieved text quoted, plain
  "couldn't find" instead of inventing, follow-ups tracked per
  person, personal rulings pointed to a scholar. It is not a
  language model: it understands the topics it knows and
  retrieves for the rest. Reciters expanded 13 to 25 (Nasser
  Al-Qatami, Maher Al-Muaiqly, Saad Al-Ghamdi, Abdullah
  Al-Juhani, Salah Bukhatir, Ali Al-Hudhaify, Muhammad Ayyub,
  Abdullah Basfar, Muhammad Jibreel, Yaser Salamah, Ali Hajjaj
  Al-Suesy, Ibrahim Al-Akhdar; ayah audio everyayah, full-surah
  MP3Quran servers recorded in logic.MP3QURAN_SERVERS — the
  queue is ayah-by-ayah so playback uses ayah files; word
  timing for the new reciters is estimated). Quran data falls
  back to AlQuran.cloud automatically if Quran.com's deprecated
  legacy API stops answering (same output shape, logged
  server-side; Abdel Haleem/Usmani have no edition there, so
  Saheeh International stands in during a failover). Operator
  note: hadith lookup can optionally use SunnahSource
  (sunnahsource.org, a different service from sunnah.com)
  directly — set `SUNNAH_API_KEY` (or `SUNNAHSOURCE_API_KEY`)
  in Railway; everything works with no key via islamic.app,
  and the key is never mentioned in Discord.

- **v10.5.0** — live recitation player: one message edited as
  it plays, current ayah in Arabic with the word being recited
  underlined, English translation under it, pause/play, next,
  stop and volume −/+ buttons (0–150%, remembered, also
  `/quran volume`). Word timing from Quran.com's real segments
  where available (Dosari included via chapter reciter 97);
  estimated from audio duration otherwise. Edits throttled to
  Discord's rate limits; pause freezes the underline. The
  reciters list folded into `/quran reciter` (blank) to free a
  command slot for volume. A failed voice self-check is no
  longer cached forever.

- **v10.4.2** — voice silence fix: davey pinned below 0.2
  (0.2's DAVE key-transition change vs discord.py 2.7.1 meant
  frames went out unencrypted — speaking ring, no sound);
  ayah audio is downloaded and validated before playing, the
  bot waits for the DAVE session before the first ayah, and a
  startup self-check proves the audio pipeline makes sound.
- **v10.4.1** — Yasser Al-Dosari added as a reciter
  (`/quran reciter dosari`). He is not on Quran.com, so his
  verse audio comes from everyayah.com; works for VC recitation,
  the daily ayah voice memo, and `/quran audio`. Default reciter
  unchanged.
- **v10.4.0** — voice overhaul: `davey` added (Discord's DAVE
  voice encryption — without it `/quran join` failed), ffmpeg
  found via `FFMPEG_PATH`/PATH, plain voice errors (detail in
  server logs only), `/quran pause` (toggle) + `/quran now`, auto-leave when
  left alone in voice or after the recitation ends, one-start
  guard against double-play, startup log + `/health` voice
  readiness.
- **v10.3.0** — locked to the two people (seeded by hash, owner
  can change/reset with `/lock`; no raw ids in this public repo);
  plain channel names with in-place renames (#notes, #home,
  #duas) and new #deen, #adhan, #quran, #countdowns channels;
  daily countdowns, morning prayer times + adhan posts, daily
  random ayah with recitation audio attached (also on
  `/quran daily` and `/quran random`); photo cards in vault and
  search; up to five photos per `/vault add`; duplicate-photo
  detection by content hash; scheduled letters (`open_on`);
  `/daily on|off|status`; album export zip of actual files;
  weekly backup DM (`/backup weekly on|off`); `/repair`;
  evening DM check-in with done/not-yet buttons; deen goals
  separate from nikah prep, each with a live #deen board and
  chart image, daily logging until the timeline finishes;
  plain-language copy pass throughout. Pillow added for charts.

- **v10.2.2** — bot messages no longer mention hosting, variables, or other technical setup; plain language only.

- **v10.2.1** — removed the encryption-key feature at the
  owner's request: no key to configure, sealed letters/duas are
  access-controlled storage (author/recipient-only open, never in
  search/logs/exports for others), `cryptography` dependency
  dropped. Any ciphertext the short-lived v10.2 option wrote is
  migrated back to plaintext automatically on boot if its key is
  still in the environment (backup first, verified); without it,
  those records are preserved untouched and sealed features
  pause rather than overwrite anything.

- **v10.2.0** — guided `/onboard` wizard (persisted progress);
  custom reminders (`/remind`, timezone-aware, repeating,
  restart-safe, exactly-once); paged SQL list/search +
  stats/timeline aggregates; local TF-IDF vector similarity
  blended into unified search (stdlib, not AI embeddings);
  hourly rotated metrics snapshots + `/health export`; channel
  routing by persisted ID (renames safe). New stores:
  reminders/onboarding/channels. No command renamed or removed;
  no new required Railway setup.

- **v10.1.0** — camera-roll photo picking on slash commands:
  `/vault add` and `/home add` are new; `/pets add`, `/sunset add`,
  `/outfit add`, `/cook done` and `/letter write` gained a `photo`
  attachment option (picked photo wins over a pasted link). Picked
  photos are re-posted into the feature channel and saved against
  that message, so link-refresh/journal/search keep working.
  `,vault add` / `,home add` accept a message link. No command
  renamed or removed; no new Railway setup.

- **v10.0.0** — SQLite data layer with safe JSON migration and
  dual-write rollback; full backup/restore (daily, retention,
  checksums); expiring-link refresh; unified plain-words search
  (FTS5 + fuzzy, sealed-text privacy); timeline/stats/tags/
  relate/anniversaries; central allowlist auth; resilient
  Quran.com/Aladhan HTTP (retries, Retry-After, honest failure);
  health/metrics; optional sharding config; graceful SIGTERM;
  multi-attachment photos all saved. No command renamed or
  removed; no new required Railway setup.
- **v9.2** — explicit nixpacks install so PyNaCl lands.
