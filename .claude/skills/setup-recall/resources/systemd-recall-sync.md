# Local sync timer for Linux (systemd)

The "no credentials on the server" alternative to the built-in scheduler (ADR-0005): run
`recall sync` on your own machine (or any always-on box) against `DATABASE_URL`. Recall reads
the repo-root `.env`. Replace `<repo>` and `<user>`.

**`~/.config/systemd/user/recall-sync.service`**

```ini
[Unit]
Description=Recall sync (pull TLDR Gmail -> ingest -> embed)

[Service]
Type=oneshot
WorkingDirectory=<repo>/backend
ExecStart=/usr/bin/env uv run recall sync --lookback 1y
```

**`~/.config/systemd/user/recall-sync.timer`**

```ini
[Unit]
Description=Run Recall sync daily

[Timer]
OnCalendar=daily
Persistent=true

[Install]
WantedBy=timers.target
```

**Enable:**

```sh
systemctl --user daemon-reload
systemctl --user enable --now recall-sync.timer
systemctl --user list-timers | grep recall     # confirm it's scheduled
journalctl --user -u recall-sync.service -n 50  # logs
```

Change the cadence via `OnCalendar=` (`daily`, `*-*-* 06:00:00`, `weekly`, etc.).

---

## Plain cron (any Unix)

```cron
# daily at 06:00 — replace <repo> and the uv path (`which uv`)
0 6 * * * cd <repo>/backend && /usr/local/bin/uv run recall sync --lookback 1y >> ~/.recall/sync.log 2>&1
```
