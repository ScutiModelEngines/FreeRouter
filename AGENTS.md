# FreeRouter

The FreeModels router (moved out of `../ClaudeBridge`) and its free providers as one Docker Compose stack. It serves the Anthropic `/v1/messages` and the OpenAI `/v1/chat/completions` and `/v1/responses` formats on port 29659 and has its own web UI. Spec: `../../../.agents/specs/FreeRouter.md`.

## Commands
- Stack: `docker compose up -d --build`. `run.bat` is a menu: deploy (copies files, starts nothing) and the provider combo tools.
- Run locally: `uv run python -m freerouter` (port 29659, data in `.data/`, UI from `./web`).
- Tests: `uv run pytest tests/test_<area>.py`. Set `UV_CACHE_DIR=D:/.uv-cache`.
- UI (in `frontend/`, pnpm only): `pnpm dev`, `pnpm build` (writes `../web`), `pnpm test`.
- Server update without a password: `run.bat` option U, or copy the package to `/tmp/freerouter.tgz` and run `sudo -n /opt/freerouter/update`. `tools/server_update.sh` runs as root on an untrusted package: never let it take `docker-compose.yml`, `providers/`, `.env` or `data/`. After changing it, the user installs it again with option S.
- Never read or print `.env.client`; `tools/chat_check.py` reads it itself.
- Move from ClaudeBridge, run once by the user: `python tools/move_from_claudebridge.py`.

## Layout
- `providers/<name>/` - one provider: `compose.yml`, `.env.example`, ignored `data/`. A new one is a folder, an `include` line in `docker-compose.yml` and an entry in `providers.py`.
- `frontend/` - Vue 3 + TypeScript UI, with the frame, tokens, theme and phone look of `../../../Templates/ConsoleTemplate`. `src/app.config.ts` lists the pages; `src/shell/` is the frame (`PhoneHead` puts a title, a back arrow and buttons in the phone header); `src/styles/phone.css` is the phone look (767px and below). `tests/` - Python tests.

Modules in `src/freerouter/`:
- `app.py` builds everything; `__main__.py` runs uvicorn; `pages.py` serves the UI, its `<base href>` and CSP.
- `serving.py`, `serving_stream.py` - `/v1` routes, the turn and the streamed answer. `hedge.py` finds the route that answers: failover, a second route next to a slow one (its loser is `superseded`, never a failure), at most 120 s to start and 60 s of silence. `answer_start.py` checks that an answer really started, so a provider error inside a 200 also fails over. `lost_call.py` finds a tool call that arrived as text, which fails over too.
- `wire.py` - what an API format must do; `openai/` - the two OpenAI formats, translated to and from the Anthropic form that routing, pins and records use.
- `media/` - everything that is not chat (`kinds.py` lists the kinds): free routes, failover, no content kept. `api/media.py` serves the Media and Playground pages; `api/playground.py` is the Playground's chat, which goes through `serving.py` with the admin session in place of a client key. Pages may show an old model list while a new one loads; a request never uses an old list, because a price may have changed.
- `accounts.py` - each key of a provider is an account: a limit rests only that account for that model (all of it on OpenLLM), and the route cools down when every account rests.
- `gateway.py` - calls to a provider. `registry/` - discovery, tiers, evidence, history, cooldowns, imports.
- `serving_record.py` builds the one record of each request; `sessionlog/` masks, queues and stores it in `sessions.db`.
- `sessionlog/stats.py` - numbers of each turn in their own small table; `analysis.py` turns them into the charts of `/api/analysis`.
- `provider_watch.py` checks each connected provider every 5 minutes (`provider_health.py`) and keeps health and cooldown counts in `provider_health.db` (`provider_history.py`) for the Reliability charts.
- `notifications.py` builds the bell's list from the saved provider checks and benchmark runs; only the times of the last read and clear are stored (`settings.db`).
- `autoprobe.py` probes failed or long-untested verified-free routes.
- `pins.py` tool-call pins, `pinned.py` pinned named models, `live.py` current route per session.
- `protocol*.py` Anthropic/chat translation; `tool_arguments.py` removes `<value#hex>` tags from tool inputs; `streaming.py`, `limits.py`, `errors.py`, `choices.py`, `views.py`.
- `providers.py`, `sources.py`, `settings_db.py` - provider list, saved connections, encrypted settings.
- `auth.py`, `web_request.py` - admin session, client keys, request checks. `admin_sessions.py` saves session digests so a restart keeps the sign-in.
- `api/` - `/api/*`; `benchmark.py`, `benchmark_plan.py`, `probe.py` - custom benchmark; `benchmark_log.py` keeps the last 100 finished runs in `benchmarks.db`; `previews.py`.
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
- A PC window has two shapes: landscape, and portrait (768px or wider and taller than wide; `ui/portrait.ts` and the same media query). Portrait shows the icon rail only. A page with `page-fit` is at least as high as the window; its `fit-rest` part takes the free height and scrolls inside (`styles/orientation.css`). Check a layout change at 1920x1080 and 1080x1920.
- Cards stay cards. Every page keeps the same side margin (`--page`, 16px) left and right, on phones too: a panel, card or table never runs to the screen edge and never merges with its neighbour. Panels are `--gap` apart. Inside a panel, title, text, fields and tables start at `--gutter` (16px, 20px on phones); cards inside a panel share one padding. An icon goes after a title, not before it. Take a scrollbar's room out of the padding with `--sb`, never with a number: it is 0 on touch screens.
- No outlines on panels, cards, dialogs or text boxes: each shows by its own background (`--surface`, `--panel`, `--float`, `--field`). Text boxes use `--field` and `--field-focus`. Thin lines only divide rows or sections inside a box; dashed ones mark an empty slot or a place to drop.
- Motion stays smooth: animate only `transform`, `opacity` or `clip-path` on anything large. Never animate `width`, `height`, `margin`, `left` or `top` of something that holds the page, because every frame lays it out again. To move a big part, give it its final place at once and slide it there with `transform` (see `toggle` in `AppShell.vue`). Never set a changing CSS variable on `:root`: every element inherits it and restyles.
- Keep the `fcc` network private to FreeRouter: port 8081 has no sign-in and is never published.
- Providers are unmodified upstream installs. No `depends_on` from the router to a provider.
- The image starts as root only to give `/data` (host `./data`) to uid 1000, then runs as that user.
- Keep files under about 300 lines.

## Routing notes
- Public IDs are `freemodels-light|standard|heavy|extreme` and named models (`choices.py`). Do not rename them.
- `Registry` keeps the state in memory after the first read. Code that writes `freemodels_registry.json` itself must set `registry._state = None` (`api/move.py`).
- A tool ID without a pin is sent upstream unchanged.
- A session keeps its last route, for tiers and named models, while that route is within 10% success and 1.5x (or 2 s) first-token time of the best. Providers get a hashed session ID in `x-session-id`.
- A request with tool results of a pinned route gets no second route while that route is asked.
- A tier drops a route from its first choices when it writes at under half the best measured tok/s (answers of 100+ tokens).
- State stays in `freemodels_registry.json`, `freemodels_pins.json` and `freemodels_pinned.json` in the data folder.
- Tier evidence and tool-call pins are tied to a fingerprint of source name, URL and first key: changing one drops them. Removing the first account keeps the tiers (`registry.rebind`).
- Media: embeddings never switch model; an OmniRoute model answers unasked only with `:free` in its ID (its zero token price hides image, audio and per-request prices), any other only when the user chose it; a priced one is never listed. `/v1/models` stays chat only unless `?kind=` asks, because ClaudeBridge offers every row as a chat model.
- Pins and live routes are per client key and session.
- FreeClaudeCode's model list carries no price; its routes need verified or opted-in free pricing.
- OpenLLM counts only `OPENLLM_FREE_MODELS` (`registry/catalog_rows.py`) as free without a price, and a limit cools the whole provider.
