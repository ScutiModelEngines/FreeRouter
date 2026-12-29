# FreeRouter

The FreeModels router (moved out of `../../ClaudeBridge`) and its free providers as one Docker Compose stack. It serves the Anthropic `/v1/messages` and the OpenAI `/v1/chat/completions` and `/v1/responses` formats on port 29659 and has its own web UI. Spec: `../../../../.agents/specs/FreeRouter.md`.

## Commands
- Stack: `docker compose up -d --build`. `run.bat` is a menu: deploy (copies files, starts nothing) and the provider combo tools.
- Run locally: `uv run python -m freerouter` (port 29659, data in `.data/`, UI from `./web`).
- Tests: `uv run pytest tests/test_<area>.py`. Set `UV_CACHE_DIR=D:/.uv-cache`.
- UI (in `frontend/`, pnpm only): `pnpm dev`, `pnpm build` (writes `../web`), `pnpm test`.
- Server update without a password: `run.bat` option U, or copy the package to `/tmp/freerouter.tgz` and run `sudo -n /opt/freerouter/update`. `tools/server_update.sh` runs as root on an untrusted package: never let it take `docker-compose.yml`, `providers/`, `.env` or `data/`. After changing it, the user installs it again with option S.
- Never read or print `.env.client`; `tools/chat_check.py` reads it itself.

## Layout
- `docs/manual.md` - how to use it; `docs/technical.md` - request flow, data, deployment. `README.md` stays short.
- `tools/` - run on the PC only. `combos.py omniroute|freellmapi <command>` tests a provider's models and builds its combos (`run.bat` options 2 to 5); its code is `provider_models/`: shared rules at the top, a folder for each provider. It reads the provider's `.env` and writes to its `.analysis/`.
- `providers/<name>/` - one provider: `compose.yml`, `.env.example`, ignored `data/`. A new one is a folder, an `include` line in `docker-compose.yml` and an entry in `providers.py`.
- `frontend/` - Vue 3 + TypeScript UI, with the frame, tokens, theme and phone look of `../../../../Templates/ConsoleTemplate`. `src/app.config.ts` lists the pages; `src/views/` has one `*View.vue` per page (`views/testing.ts` opens them in tests); `src/shell/` is the frame (`PhoneHead` puts a title, a back arrow and buttons in the phone header); `src/styles/phone.css` is the phone look (767px and below). `tests/` - Python tests.

Modules in `src/freerouter/`, a folder for each part of the work:
- `app.py` builds everything; `__main__.py` runs uvicorn; `pages.py` serves the UI, its `<base href>` and CSP.
- `api/` - `/api/*` routes and the checks of their bodies, no business rules.
- `serving/` - the `/v1` chat routes. `service.py` answers them; `planner.py` checks a request and lines up its routes (`request_facts.py` reads what it needs to know); `relay.py` translates the answer. `hedge.py` finds the route that answers: failover, a second route next to a slow one (its loser is `superseded`, never a failure), at most 120 s to start and 60 s of silence. `lost_call.py` finds a tool call that arrived as text, or the provider's note that it refused the call; both fail over. `pins.py` tool-call pins; `live.py` current route per session; `record.py` builds the one record of each request; `wire.py` what an API format must do.
- `answer_start.py` checks that an answer really started, so a provider error inside a 200 also fails over.
- `openai/` - the two OpenAI formats, translated to and from the Anthropic form that routing, pins and records use.
- `protocol/` - Anthropic to chat (`request.py`, `messages.py`) and chat stream to Anthropic (`stream.py`, with `chunk.py` checking a chunk and `tool_call.py` holding one call); `tool_arguments.py` removes `<value#hex>` tags from tool inputs, and the newline that a provider (`xkiro` with Qwen models) leaves before every input; the first text input decides whether a call has it.
- `registry/` - `Registry` answers which routes exist and may be used. It holds `catalog` (`discovery.py`, the cached lists that `fetch.py` loads), `records` (evidence, observations, cooldowns, windows), `use` (`route_use.py`, in memory only) and `state_file`. `judge.py` judges one route, `prices.py` has the public prices, `history.py` reads observations: results, never their age, decide whether a route still works. `labels.py` holds the labels of the session records, which count in the ranking.
- `media/` - everything that is not chat (`kinds.py` lists the kinds): free routes, failover, no content kept. `service.py` answers, `line_up.py` holds which model is asked and what rests, `upstream.py` sends one request. `api/media.py` serves the Media and Playground pages; `api/playground.py` is the Playground's chat, which goes through `serving/` with the admin session in place of a client key. Pages may show an old model list while a new one loads; a request never uses an old list, because a price may have changed.
- `benchmark/` - `service.py` the runs, `plan.py` which routes, `run.py` one run, `runner.py` tests its routes side by side, `probe.py` one test, `tasks.py` the small tasks of each tier that a test asks, `log.py` the last 100 finished runs in `benchmarks.db`. `autoprobe.py` probes failed or long-untested free routes; one with an unknown price only while it fails and once a day, a paid one never.
- `provider_checks/` - `watch.py` checks each connected provider every 5 minutes (`health.py`) and keeps health and cooldown counts in `provider_health.db` (`history.py`) for the Reliability charts. `tier_watch.py` tells the bell when a tier has fewer than two working routes.
- `accounts.py` - each key of a provider is an account: a limit rests only that account for that model, and the route cools down when every account rests.
- `gateway.py` - calls to a provider; `streaming.py`, `limits.py`, `errors.py` help it.
- `sessionlog/` masks, queues and stores records in `sessions.db`; `seal.py` encrypts their text; its `stats.py` keeps the numbers of each turn in their own small table, which `analysis.py` turns into the charts of `/api/analysis`.
- `notifications.py` builds the bell's list from the saved provider checks, benchmark runs and `events.py` (tiers and backups, the last 50); events and the times of the last read and clear are in `settings.db`.
- `backup.py` copies the settings, keys and model choices to `backups/` once a day or by hand. `restore.py` checks a backup and lays it in `backups/restore-ready/`; `__main__.py` then builds the app again, and `apply_ready` puts the files in place before any store opens. Never write restored files into a running service: the stores keep their state in memory. A new small file in the data folder is copied by itself; a new database is not.
- `providers.py`, `sources.py`, `settings_db.py` - provider list, saved connections, encrypted settings. `atomic_file.py` writes a JSON file whole or not at all.
- `auth.py`, `client_keys.py`, `web_request.py` - admin session, client keys, request checks. `admin_sessions.py` saves session digests so a restart keeps the sign-in.
- `choices.py`, `pinned.py`, `views.py` - tiers and named models, the pinned ones, what the Models page shows. `spellings.py` gives the spellings of one model one name; `route_names.py` holds the routes and models that the admin moved to another named model, and the tier the admin gave a named model, which wins over every other tier (`Registry.names`), and only it decides which named models a route answers for.
- A loop over every route (about 9,000) runs in `asyncio.to_thread`, never on the event loop: there it stops every request, chats included.
- `stalls.py` - logs requests that start after 2 s (not model calls) and event loop freezes over 1 s with their code place; `/api/stalls` shows the last 100 since the start.
- `fcc_admin.py` - `/admin/*` proxy to FreeClaudeCode; `freellmapi_admin.py` - FreeLLMAPI dashboard login.

## Rules
- No log line holds a key, header, prompt, tool input or answer text. Keep uvicorn's access log off. Conversation text is kept only in `sessions.db`, masked.
- Never read or print `.env`, `data/`, `.data/` or a provider's `data/` folder.
- Settings and secrets that change at run time live in `settings.db`, edited in the UI. A missing or wrong `secret.key` never overwrites them.
- `/v1/*` needs a client key; `/api/*` needs the admin session (changing calls also `X-FreeRouter-UI: 1`); `/health` needs nothing.
- UI and redirects use relative URLs only (ServiceHub proxies below `/s/<id>/`).
- A colour token has both themes in one line: `light-dark(light, dark)`. Never `@media (prefers-color-scheme)`: it ignores the theme the user chose.
- Every password or key input is `frontend/src/ui/PasswordField.vue` (show/hide button), never a bare `type="password"`.
- No table or list scrolls sideways. Every table is `frontend/src/ui/DataTable.vue`: columns in order of importance, each with the `width` it needs. What does not fit is in the details dialog that a press on the row opens. Row actions are icons, three at most (two on phones), the others behind the three dots.
- Work on several rows at once, such as deleting: an `.icon-button` with `aria-pressed` starts choosing, `usePicked()` and the `picked` of `DataTable` do the rest, and the buttons of the page make room for the count, All and the action. Never a checkbox column.
- Code boxes always wrap, also in the middle of a long word, and never scroll sideways. `pre` in `styles/base.css` does it for all of them; never undo it in a component.
- A PC window has two shapes: landscape, and portrait (768px or wider and taller than wide; `ui/portrait.ts` and the same media query). Portrait shows the icon rail only. A page with `page-fit` is at least as high as the window; its `fit-rest` part takes the free height and scrolls inside (`styles/orientation.css`). Check a layout change at 1920x1080 and 1080x1920.
- Cards stay cards. Every page keeps the same side margin (`--page`, 16px) left and right, on phones too: a panel, card or table never runs to the screen edge and never merges with its neighbour. Panels are `--gap` apart. Inside a panel, title, text, fields and tables start at `--gutter` (16px, 20px on phones); cards inside a panel share one padding. An icon goes after a title, not before it. Take a scrollbar's room out of the padding with `--sb`, never with a number: it is 0 on touch screens.
- No outlines on panels, cards, dialogs or text boxes: each shows by its own background (`--surface`, `--panel`, `--float`, `--field`). Text boxes use `--field` and `--field-focus`. Thin lines only divide rows or sections inside a box; dashed ones mark an empty slot or a place to drop.
- Motion stays smooth: animate only `transform`, `opacity` or `clip-path` on anything large. Never animate `width`, `height`, `margin`, `left` or `top` of something that holds the page, because every frame lays it out again. To move a big part, give it its final place at once and slide it there with `transform` (see `toggle` in `AppShell.vue`). Never set a changing CSS variable on `:root`: every element inherits it and restyles.
- Keep the `fcc` network private to FreeRouter: port 8081 has no sign-in and is never published.
- Providers are unmodified upstream installs. No `depends_on` from the router to a provider.
- The image starts as root only to give `/data` (host `./data`) to uid 1000, then runs as that user.
- Keep files under about 300 lines.

## Routing notes
- Public IDs are `auto`, `light`, `standard`, `heavy`, `extreme` (`auto`: the Light tier picks Light, Standard or Heavy per prompt, as ClaudeBridge's Auto; `serving/auto.py`), named models as `freerouter-<slug>` (`choices.py`) and media kinds as `freerouter-<kind>`. Old `freemodels-` IDs are accepted as aliases; do not remove that. Do not rename these IDs again.
- `StateFile` keeps the state in memory after the first read.
- A tool ID without a pin is sent upstream unchanged.
- A session keeps its last route, for tiers and named models, while that route is within 10% success and 1.5x (or 2 s) first-token time of the best. Providers get a hashed session ID in `x-session-id`.
- A request with tool results of a pinned route gets no second route while that route is asked.
- A tier drops a route from its first choices when it writes at under half the best measured tok/s (answers of 100+ tokens).
- State stays in `freemodels_registry.json`, `freemodels_pins.json`, `freemodels_pinned.json` and `freemodels_names.json` in the data folder.
- Tier evidence and tool-call pins are tied to a fingerprint of source name, URL and first key: changing one drops them. Removing the first account keeps the tiers (`registry.records.rebind`).
- Media: embeddings never switch model; an OmniRoute model answers unasked only with `:free` in its ID (its zero token price hides image, audio and per-request prices), any other only when the user chose it; a priced one is never listed. `/v1/models` stays chat only unless `?kind=` asks, because ClaudeBridge offers every row as a chat model.
- Pins and live routes are per client key and session.
- Price never blocks a route, it only orders them: free, unknown price (`assumed`), then `paid` after the free routes of every tier asked for. A paid route never races another one and keeps no tool-call pin while a free route is left. `state["stopped"]` holds the routes the admin stopped.
- A probe result never clears the cached catalog: results are not in it, and a refetch takes about 3 s for every test.
- A route without a tier is `light` (`DEFAULT_TIER`).
- FreeClaudeCode's model list carries no price, and it names itself as owner of every model: the provider is read from the ID (`anthropic/<provider>/<model>`). Its plain `claude-*` names are shortcuts to the model set in its admin page: they serve tiers, never the named Claude models.
