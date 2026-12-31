# Keepsake v10 — codebase audit

Audit of v9.2 (`897d834`) before the overhaul. Findings are grouped
by what was done about them in v10.0.0.

## Architecture
- `bot.py` (~5,900 lines) held config, storage, HTTP, auth (none),
  every command and every background task; `logic.py` (~3,300
  lines) held pure feature logic and was well tested (382 tests).
- Fix: extracted `keepsake/` package (config, auth, logging, HTTP,
  store, records/search, backup, links, health, metrics) and made
  bot.py/logic.py delegate. Feature logic was deliberately not
  big-bang rewritten — it was tested and working.

## Data risks found (all fixed)
1. **No real backup.** `/backup` only displayed counts; `/export`
   covered one month of vault photos. All data lived as JSON on
   the Railway volume. → Full zip backup of every store + DB
   snapshot, daily automatic backup with retention, validated
   restore with pre-restore safety snapshot.
2. **Expiring photo links.** Stored Discord CDN URLs expire;
   export presented them as working. → Link refresher re-fetches
   the original message, caches briefly, falls back to the durable
   jump URL, never presents a dead URL as working.
3. **Corrupt JSON silently reset.** `load_json` returned a default
   on parse error; the next save overwrote the corrupt file. →
   Corrupt files are left untouched, DB mirror is served, error is
   logged loudly.
4. **Multi-attachment loss.** Dedupe by message id only saved the
   first photo of a multi-photo message. → Dedupe by attachment.
5. **No transactions / lost updates.** Load→mutate→save with no
   lock; awaits between load and save could interleave. → Store
   lock serialises storage operations; SQLite WAL + transactions;
   JSON mirror written atomically with fsync.
6. **Cook photo replace** kept a stale `message_id`. Fixed.
7. **Journal slash** ignored `add_journal` failure and reported
   success for empty notes. Fixed.
8. **Prefix letter** could create an empty letter when the text
   was only a photo link. Fixed.
9. **Reading timer restart** discarded a session that rang while
   the bot was down, and collecting state. → Collecting survives;
   a timer that rang while down enters collecting.
10. **Pot photo-only replies** did not count despite the comment.
    Fixed.

## Permission gaps found
- No allowlist: any guild member could use every command; several
  worked in DMs; `/setup` checked only the bot's permission, not
  the invoker's. Letter/dua `allowed_ids` = every human member at
  write time, so in a >2-person server anyone could open.
- Fix: central auth (`KEEPSAKE_USER_IDS` / `KEEPSAKE_OWNER_IDS`).
  When set, commands, buttons, listeners and reactions enforce it
  and `allowed_ids` becomes exactly the pair. When unset, original
  private-server behaviour is preserved, with a startup warning,
  and sensitive actions (setup, full backup/restore, health)
  require the server owner. Letter/dua open rules remain stricter
  than general auth.

## Async / external API
- Quran.com and Aladhan fetches: 15s timeout, no retry/backoff,
  no response validation beyond JSON parse, cache stampede and
  lost-update races on `quran_cache.json`.
- Fix: one HTTP helper — bounded retries, exponential backoff
  with jitter, `Retry-After` respected, permanent 4xx not
  retried, non-object JSON rejected, failures counted in metrics
  and reported honestly (never fabricated religious content).

## Reliability
- Adhan loop had no error handler (one exception could kill it);
  duplicate-task risk on reconnect; no graceful shutdown.
- Fix: loop error handler, start-once guards, SIGTERM/SIGINT
  handler that closes the DB cleanly, health/metrics command.

## Test gaps
- No tests for storage corruption, backup/restore, search privacy,
  authorization, link expiry, HTTP failure, or scale.
- Fix: `tests/test_v10.py` (+30 tests) and `scripts/load_test.py`
  (mocked, 10k records). Suite: 382 → 412 tests.

## Known limitations kept deliberately
- Single-process, single SQLite writer. The repository layer
  (`keepsake/store.py`) is the seam for Postgres later; no
  distributed infrastructure was added for a two-person bot.
- Channel routing is still by channel name (renames break it);
  documented, not changed, to preserve behaviour.
- Sealed letters/duas are access-controlled, not encrypted;
  opening reveals in-channel by design (unchanged).
