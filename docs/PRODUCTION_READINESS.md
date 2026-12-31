# Keepsake — production readiness gate

Status key: **done** (evidence in repo), **partial** (real but
bounded), **not started** (designed, not built). Nothing here is
marked done without a test or a measured result behind it.
Keepsake is not claimed flawless.

## Scale architecture
- [x] **done** — Optional sharding: `KEEPSAKE_SHARD_COUNT` /
  `KEEPSAKE_SHARD_IDS` switch to `AutoShardedBot`; unset =
  current single-process deployment, unchanged.
- [ ] **partial** — Sharding is config-ready but **untested live**
  (no multi-shard deployment exists to test against).
- [x] **done** — Discord rate limits: discord.py's built-in
  handling is relied on (no hardcoded limits); external APIs use
  bounded retries + jittered backoff + `Retry-After`.
- [x] **done** — Long interactions deferred (search, timeline,
  backup); expired/failed interactions get a plain error with a
  correlation ref, never a traceback.
- [ ] **not started** — Multi-instance deployment. Requires
  Postgres + shared cache + distributed locks. The store layer
  (`keepsake/store.py`) is the interface seam; SQLite is a
  single-writer database and that limit is real.

## Performance
- [x] **done** — Hot paths audited; search runs off the event
  loop (`asyncio.to_thread`) behind a concurrency semaphore;
  expensive commands rate-limited.
- [x] **done** — Bounded caches: link-refresh TTL cache, Quran
  cache capped at 200 entries, metrics ring buffers, records
  projection cached and invalidated on write.
- [x] **done** — DB indexes (kind, month, message id, store),
  FTS5, query limits, paged results (10/page).
- [x] **done, measured** — `scripts/load_test.py` (mocked, no
  token): 10,000 records imported in ~0.7s; 300 searches queued
  at bot-like concurrency: **p50 98ms, p95 121ms, p99 152ms,
  55/s, 0 errors**; 200 concurrent-writer saves, 0 errors,
  integrity ok; API failure injection (429→500→200) recovered.
  Bottleneck found and fixed during this work: per-record fuzzy
  matching (p95 was 3.9s before the fix).
- [ ] **partial** — Some list commands still load a whole store
  to show one page (JSON-mirror design). Fine at private scale;
  the records table is the path to paged queries at large scale.

## Observability / admin
- [x] **done** — Metrics registry: uptime, command usage/failures,
  API failures, rate-limit events, search p50/p95, event-loop lag
  probe, RSS memory. Surfaced by owner-only `/health` with
  liveness vs readiness vs database/backup/task/shard status.
- [x] **done** — Structured logs with correlation refs; redaction
  filter for tokens and signed CDN URLs; private bodies are never
  logged.
- [ ] **partial** — No external metrics export (Prometheus etc.);
  in-process only, resets on restart.

## UX / onboarding
- [x] **done** — `/setup` creates channels (owner-only now);
  `/help` paged categories cover every command exactly once
  (test-enforced); consistent error shape: what happened, whether
  anything was saved, next step, ref id.
- [ ] **partial** — No guided multi-step onboarding wizard;
  setup + help + README walkthrough are the onboarding path.
  Authorizing the second member is via `KEEPSAKE_USER_IDS`.

## Data protection
- [x] **done** — Full backup (all stores + DB snapshot, manifest
  + sha256), daily automatic backup, retention
  (`KEEPSAKE_BACKUP_KEEP`, default 14), optional owner DM.
- [x] **done** — Restore is owner-only, confirmation-gated,
  checksum-validated, with a pre-restore safety snapshot;
  corrupt backups are refused and change nothing (tested).
- [x] **done** — Export with refreshed links; user-data deletion
  path (`delete_user_data`, owner-run, scoped, counted).
- [x] **done** — Migration: idempotent, hash-checked, originals
  untouched, corrupt files quarantined by non-overwrite, rollback
  to v9.2 reads the JSON mirror. Standalone runner:
  `python scripts/migrate.py`.

## Release engineering
- [x] **done** — Pinned deps (`discord.py==2.7.1`,
  `PyNaCl==1.5.0`), Python 3.12 consistent across
  `.python-version` / `runtime.txt` / nixpacks.
- [x] **done** — Env validation at startup with clear log lines;
  missing `DISCORD_TOKEN` exits with instructions, not a mystery
  crash loop. Every new variable has a safe default.
- [x] **done** — Graceful SIGTERM (Railway redeploy) closes DB.
- [x] **done** — CI workflow (`.github/workflows/ci.yml`): fresh
  install from requirements, full test suite, load-test smoke.
  If GitHub blocks the workflow file on push permissions, it is
  held locally and the rest still ships.
- [x] **done** — Railway: worker, `python bot.py`, nixpacks
  builder, no PORT/web server, all state under `DATA_DIR`
  (volume). Zero required new setup beyond v9.2's.

## Remaining limitations (honest list)
1. SQLite single-writer; one process owns the data directory.
2. Sharding untested live; multi-instance needs Postgres.
3. Search is lexical + fuzzy + structured NL parsing — no
   semantic embeddings, no AI (by design; optional later behind
   the same interface).
4. Sealed content is access-controlled, not encrypted at rest.
5. Channel routing by name; renames break auto-indexing.
6. Metrics are in-process only.
