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
- [x] **done (v10.2)** — List/search surfaces (vault, home, pets)
  read one page via SQL `LIMIT/OFFSET` + `COUNT`; stats and
  timeline use SQL aggregates. JSON mirror remains the rollback
  path; output format unchanged. Measured: 100 paged lists at
  10k records p95 4.6ms; stats aggregate 8.2ms.
- [x] **done (v10.2)** — Local TF-IDF vector similarity blended
  into unified search (stdlib only, no model download, not AI
  embeddings), explainable “similar words” reasons, sealed
  bodies never indexed. Search p95 151ms at 10k records with
  vectors on (target <250ms).

## Observability / admin
- [x] **done** — Metrics registry: uptime, command usage/failures,
  API failures, rate-limit events, search p50/p95, event-loop lag
  probe, RSS memory. Surfaced by owner-only `/health` with
  liveness vs readiness vs database/backup/task/shard status.
- [x] **done** — Structured logs with correlation refs; redaction
  filter for tokens and signed CDN URLs; private bodies are never
  logged.
- [x] **done (v10.2)** — Hourly rotated metrics snapshots under
  `DATA_DIR/metrics/` (bounded, JSON, no private data) plus
  owner-only `/health export` attachment.
- [ ] **not started** — External Prometheus endpoint: would need
  a web process, which Keepsake deliberately does not run.

## UX / onboarding
- [x] **done** — `/setup` creates channels (owner-only now);
  `/help` paged categories cover every command exactly once
  (test-enforced); consistent error shape: what happened, whether
  anything was saved, next step, ref id.
- [x] **done (v10.2)** — Guided `/onboard` wizard: privacy,
  channel status, authorizing the second member
  (`KEEPSAKE_USER_IDS` explained, auth mode shown, no ids
  exposed), first photo/search/backup steps, persisted
  per-user progress (resumes after restart), duplicate-click
  guards, authorized-only.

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

## v10.2 additions
- [x] **done** — Custom reminders: timezone-aware parsing (IANA,
  abbreviations, offsets), daily/weekly repeats, self/both,
  persisted, restart recovery, exactly-once firing (state saved
  before send), authorized-only, rate-limited, fake-clock tests.
- [x] **done (v10.2.1)** — Encryption-key feature removed at
  the owner's request. Sealed letters/duas are access-controlled
  storage (author/recipient-only open; never in search, logs, or
  exports for others), no key to configure, `cryptography`
  dependency dropped. Legacy v10.2 ciphertext, if any exists,
  is migrated back to plaintext on boot when its key is still in
  the environment (backup first, verified, idempotent, stdlib
  decrypt-only recovery); without it, records are preserved
  untouched and sealed features pause. Both paths tested.
- [x] **done** — Channel routing by persisted ID from `/setup`
  (backfilled by name once); renames no longer break indexing.
- [x] **done** — Suite: 452 tests. Load test (mocked, 10k
  records): search p50 118.6ms / p95 151.0ms / p99 224.3ms,
  paged list p95 4.6ms, 200 concurrent-writer saves 0 errors.

## Remaining limitations (honest list)
1. SQLite single-writer; one process owns the data directory.
2. Sharding untested live; multi-instance needs Postgres +
   shared cache + distributed locks.
3. Vector search is local TF-IDF similarity, not AI semantic
   embeddings (by design; no paid API, no model download).
4. Sealed content is access-controlled, not encrypted at rest
   (owner's choice, v10.2.1); a stolen database/backup would
   expose sealed bodies to whoever holds the files.
5. No external metrics server (snapshot files only).
6. CI workflow file held locally (GitHub App lacks Workflows
   permission); everything else ships.
7. Live Discord behaviour is not verified from the build
   environment — smoke checklist in the release report.
