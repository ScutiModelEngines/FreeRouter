# FreeRouter technical documentation

A Python 3.12 service (Starlette, `src/freerouter/`) that also serves the Vue 3 UI (`frontend/`, built into `web/`). The providers run beside it in the same Docker Compose stack.

## A chat request

1. `serving/service.py` checks the client key and reads the request in the Anthropic form (`openai/` translates the two OpenAI formats).
2. `serving/planner.py` checks it and asks `registry/` for the routes of the chosen tier or named model, best first.
3. `serving/hedge.py` asks them through `gateway.py` until one really starts to answer.
4. `serving/relay.py` translates the answer back while it streams, and saves which route made each tool call.
5. `serving/record.py` hands one record to `sessionlog/`. The registry learns from the outcome.

## Data

Everything is in the data folder: `data/` on the server, `.data/` in development.

| File | Holds |
|---|---|
| `settings.db`, `secret.key` | Settings and encrypted secrets, and the key for them |
| `tokens.json`, `admin_sessions.json` | Client keys as hashes, and digests of the signed-in admin sessions |
| `sessions.db` | Session records (their text encrypted with a key in `settings.db`) and the numbers of each turn |
| `benchmarks.db` | The last 100 finished benchmark runs |
| `provider_health.db` | Provider checks |
| `backups/` | One folder a day with the settings, keys and model choices, for 7 days; also the last 7 made by hand or before a restore. `restore-ready/` is a checked backup that the next start puts in place |
| `freemodels_registry.json` | Evidence, observations, cooldowns and context windows of the routes |
| `freemodels_pins.json`, `freemodels_pinned.json` | Tool-call pins, and the pinned named models |
| `freemodels_names.json` | Routes and models moved to another named model, and the tiers set by hand |

## Update the server

- `run.bat` option U replaces FreeRouter's own code (`src/`, `frontend/`, `Dockerfile`, the lock files), rebuilds the image and restarts only that container. If the build fails, the old code comes back and the old container keeps running.
- Run option S once before that. It installs the update script as `/opt/freerouter/update`, owned by root, and a `sudo` rule that lets your server user run only that script without a password. Undo it on the server with `sudo bash /tmp/install_update.sh remove` (copy `tools/install_update.sh` there first).
- Whoever gets into that server user can then replace FreeRouter's code, and so reach the provider keys it holds.
- Changes to `docker-compose.yml` or `providers/` are not taken by option U. Use option 1 for them; it needs the password.

## Manage one provider

Each provider is a folder in `providers/` with its own `compose.yml`, `.env` and `data/`. Use its service name (`omniroute`, `freellmapi`, `fcc`) to update or restart it alone:

```sh
docker compose pull omniroute
docker compose up -d omniroute
```

`fcc` is built here, so use `docker compose build` instead of `pull`. To add a provider, create a folder, add one `include` entry in `docker-compose.yml` and one entry in `src/freerouter/providers.py`.

### Automatic updates

`run.bat` option P installs `tools/provider_updates.py` as `/opt/freerouter/provider_updates.py`, owned by root, with four systemd units: `freerouter-providers.service` and `.path` handle a request from FreeRouter, `freerouter-providers-nightly.service` and `.timer` run at 04:30. Run option P again after a change of the script. Undo it on the server with `sudo bash /tmp/install_provider_updates.sh remove`.

- FreeRouter's container has no access to Docker, and must not get it. It writes `data/updates/request.json` and `auto.json`; the script takes only the names of the three known providers from them and writes `status.json`.
- Versions come from the GitHub releases of FreeLLMAPI and OmniRoute and from PyPI for FreeClaudeCode. An image with a fixed tag in `.env` is never moved to another tag.
- The copy of the data before the last update stays in `providers/<name>/data.before-update/`, and the image as `freerouter-before/<name>`. An update that a restart of the server cut off is undone at the next start.
- FreeClaudeCode is always built with the newest version, also when `FCC_VERSION` is set; turn its automatic updates off to keep a version.
- Log: `sudo journalctl -u freerouter-providers -u freerouter-providers-nightly`.

### Test models and build combos

`run.bat` options 2 to 5 do this for OmniRoute and FreeLLMAPI. For single steps, run the tool itself; without a command it explains each one:

```sh
uv run --no-project tools/combos.py omniroute
uv run --no-project tools/combos.py freellmapi
```

## Develop

```sh
uv run python -m freerouter        # port 29659, data in .data/
uv run pytest
cd frontend && pnpm install && pnpm dev   # add ?fake=1 for demo data
```

`.agents/AGENTS.md` describes the modules and rules.
