# FreeRouter manual

Install and first start: [README](../README.md#start).

## Use it

FreeRouter speaks the Anthropic and the OpenAI API. Send the client key as `x-api-key` or `Authorization: Bearer`. The base address is `http://<host>:29659` for Anthropic apps and `http://<host>:29659/v1` for OpenAI apps.

| Call | What it does |
|---|---|
| `POST /v1/messages` | Anthropic Messages, streamed or whole |
| `POST /v1/chat/completions` | OpenAI Chat Completions, streamed or whole |
| `POST /v1/responses` | OpenAI Responses, streamed or whole |
| `POST /v1/messages/count_tokens` | Estimates the tokens of a message |
| `GET /v1/models` | Lists the models and whether each is ready |
| `GET /v1/models?kind=image` | Lists one kind that is not chat, or every kind with `?kind=all` |
| `GET /v1/route?session=<id>` | Shows which provider and model a session is using, and the speed and the input and output tokens of its last answers |
| `GET /health` | Answers `{"status": "ok"}` without a key, also when providers are down |

The models are `auto`, `light`, `standard`, `heavy`, `extreme` and the named models on the **Models** page, whose IDs start with `freerouter-`. The old `freemodels-` IDs (`freemodels-light`, `freemodels-qwen4`) still work. `auto` asks the Light tier to pick Light, Standard or Heavy for each new prompt (never Extreme, Standard if it gets no answer), as Auto does in ClaudeBridge; a tool turn keeps the tier picked for its prompt. Send a session ID in `x-claude-code-session-id`, `session-id` (Codex does this itself) or `x-session-id`. It groups the turns under **Sessions**, keeps the session on one route and shows that route in `/v1/route`.

### OpenAI apps

Routing, failover, images, tool calls and session records are the same for both APIs. For Codex, put the client key in the environment variable `FREEROUTER_KEY` and add this to `~/.codex/config.toml`:

```toml
model = "heavy"
model_provider = "freerouter"

[model_providers.freerouter]
name = "FreeRouter"
base_url = "http://<host>:29659/v1"
env_key = "FREEROUTER_KEY"
wire_api = "responses"
```

Codex warns that it has no metadata for the model and uses its defaults.

- FreeRouter stores no responses. `previous_response_id`, `conversation`, `background` and stored prompts are refused; the app sends the whole input each time.
- Tools that OpenAI runs itself, such as `web_search`, are left out without an error in Responses. Function, custom and namespaced tools work.
- `response_format` and `text.format` go to the provider unchanged. A free model may ignore them.
- `n` above 1, `logprobs`, audio and the old `functions` field are refused. `seed`, penalties and reasoning settings are ignored.

### Embeddings, images, audio and more

These calls have the same addresses as in LocalRouter and take the same client key. The model name is optional.

| Call | Model | Must have |
|---|---|---|
| `POST /v1/embeddings` | `freerouter-embedding` | `input` |
| `POST /v1/rerank` | `freerouter-rerank` | `query`, `documents` |
| `POST /v1/audio/speech` | `freerouter-speech` | `input` |
| `POST /v1/audio/transcriptions` | `freerouter-transcription` | an uploaded `file` |
| `POST /v1/images/generations` | `freerouter-image` | `prompt` |
| `POST /v1/videos/generations` | `freerouter-video` | `prompt` |
| `POST /v1/systemone` | `freerouter-decision` | `state`, `questions` |
| `POST /v1/ocr` | `freerouter-ocr` | an uploaded `file`, or a `document` |
| `POST /v1/search` | `freerouter-search` | `query` |

- The **Media** page shows which model answers each kind. You can choose the model there.
- The **Playground** page has a chat that shows which route answered. It also sends a test to each kind and shows the answer: text, image, sound or video. Both use your quota, and nothing of them is saved or counted in Analysis.
- If a route fails, the next free one answers, and the failed one rests. The `x-freerouter-provider` header names the provider that answered.
- **Embeddings never change model by themselves**, because vectors of different models do not mix. Choose the model on the Media page first.
- Only free models are used by themselves: FreeLLMAPI's, and OmniRoute's with `:free` in the ID. OmniRoute often shows a price of zero for images and audio that do cost money, so its other models are used only if you choose them. A model that shows a price is never listed.
- Which kinds really work depends on the keys you saved in FreeLLMAPI and OmniRoute. Use **Test** to find out.
- A web search also takes `max_results` (1 to 10, normally 5) and `topic` (`general` or `news`). It answers `{"results": [{"title", "url", "snippet"}]}`. OmniRoute is asked first, then FreeLLMAPI.
- An image comes back as `b64_json` unless you ask for `response_format: "url"`. A video can take up to 5 minutes.
- These requests are counted in Analysis. Their content is not saved.

`run.bat` option 6 sends a short real chat. It takes the key from `FREEROUTER_CLIENT_KEY=...` in `.env.client` beside `run.bat`, or asks for it. That file is ignored by git and never copied to the server.

## How Smart routing behaves

- A tier orders its routes by recent success, counted so that a few passes do not beat many, and lets equal routes take turns. A label you give under **Sessions** counts as three results for the route that answered: `good` as passes, `bad` and `wrong model` as failures. The newest 10 labels of a route count.
- A limit, error or timeout before the answer starts moves the request to the next route. When a tier has no route left, the tiers above it follow. Extreme has none above it, so Heavy follows; the Sessions page shows which model answered.
- **Slow start**: after twice its usual start time (at least 5 seconds) a second route is asked too, and the first answer wins. This uses a little more free quota. A request that returns tool results waits for the route that made the call.
- **Time limits**: all routes together get 120 seconds to start an answer. An answer that then stays silent for 60 seconds ends with an error, and its route rests for a minute.
- **One route per session**: a session keeps its last route while that route is about as reliable and quick as the best one, so the provider can reuse its prompt cache. This needs a session ID in the request; Claude Code and Codex send one.
- Images are passed on. If every route refuses them, the request is sent once more without them. Thinking blocks are dropped.
- **Move a route to another model**: open a named model on the Models page. Under Catalog routes, the arrow of a route moves that one route, and the arrow at the top moves every route of the model, also ones found later. The model you choose then answers with them, so move only routes of the same model. The undo button moves them back. Requests that still use the old name go to the new model.
- **Set the tier of a model**: open a named model on the Models page and choose its Tier. It is used for every route of the model, now and later, and wins over the tier of the provider and of a test; a benchmark never changes it. A route also needs a passed test; a test that passed before you chose the tier counts. **Automatic** removes your choice.
- **Test a route**: open a named model on the Models page. The chart button of a route tests that route, and the one at the top tests every route of the model. It is a normal benchmark run, so it uses free quota and is listed under History. A test sends up to 3 requests: a tool call, the use of its result, and three small tasks of the route's tier, of which two must be right. In a tier you chose yourself, the tasks are only shown. A route that gives no complete answer to the tasks still passes. The test includes routes that can cost money.
- **Price never keeps a route out of Smart**: free routes go first, then routes with an unknown price. Paid routes go last, after the free routes of every tier the request may use, and a second route next to a slow one is never a paid one. A paid route that made a tool call gives way to a free route as soon as one is ready. If the provider charges, you pay. **Stop using**, below a paid or unknown price in the details of a model, keeps that route out of Smart and out of tests until you press **Use again**.
- **A model without a tier counts as Light** until you choose one.
- **A route leaves Smart by its results, never by date**: after 3 failed tests in a row (a refused key counts as one), or 10 tries in a row without a success, timeouts included. One pass brings it back.
- **How a benchmark spends its time**: it tests the providers with the most routes first, at most two routes at a time for one provider, and one at a time after that provider reaches a rate limit. In a run without a request cap, a route that sends nothing for 20 seconds moves to the end and is tested again with the full timeout. The run waits at most 2 minutes for a limit to end. Routes that rest longer stay untested: press **Continue run** later.
- **A stopped benchmark can continue**: press **Continue run** on Results, or the play button of the run under History. A finished run can continue too when routes stayed untested, for example because of a rate limit. It tests only the routes without a final result, also after a restart of the server.
- **Automatic probes** (Benchmark page, History) test one failed or long-untested free route every 15 minutes, so it can come back. They are on by default with a budget of 100 requests a day (UTC). A route with an unknown price is probed at most once a day, and only while it fails; if the provider charges for it, you pay. Paid routes are never probed.
- **A warning on the Dashboard** names each connected provider whose checks have failed for 15 minutes.
- **The bell tells when a tier runs low**: one working route left, or none, in three checks in a row (about 10 minutes). It tells again when the tier has two or more.
- **Provider checks** run every 5 minutes for each connected provider: is it healthy, and how many of its routes are in cooldown. They send no model request. Analysis, Reliability draws them from the day this version starts; checks older than 400 days are removed.

## Provider updates

Each card on the **Connections** page shows the version of the provider and whether a newer one is out. The round arrow at the top checks again; the download button of a card installs the new version now.

- **Auto** is on for every provider until you turn it off. New versions are then installed at 04:30 server time, one provider after the other. A provider is away for about a minute; the others answer meanwhile.
- Before each update its data is copied. If the new version does not answer within 5 minutes, the old version and its data come back, the bell tells you, and that version is not tried again by itself.
- "Answers" means its health page. A new version that starts but handles models worse is not noticed; turn **Auto** off for a provider whose updates cause trouble.
- It works after `run.bat` option P has set it up on the server once.

## Session records

Every message, chat or response request from a signed-in client is recorded with its full text: prompts, code, tool output, the answer, and which routes were tried. A request refused by the client key's rate limit is not recorded. The **Sessions** page shows the records, lets you label a turn `good`, `bad` or `wrong model`, deletes a session and downloads JSONL.

- Strings that look like keys or passwords are masked first. Masking is best effort, so a secret can stay in a record.
- Records are in `data/sessions.db`. Prompts, tool output and answers are encrypted; times, models, routes, errors, labels and notes are not. The key is in `settings.db`, which `secret.key` protects, so without those two files the records are lost. Anyone with the admin password, or with the whole `data/` folder, can still read them. A JSONL download is not encrypted.
- Records from before the encryption are encrypted in the background after the update. A FreeRouter version from before it cannot read them.
- The size limit is 20 GB by default. Over it, the oldest sessions without a label are deleted first.

## Backup

Once a day (UTC) FreeRouter copies its settings, saved keys, `secret.key` and model choices to `data/backups/<date>/` and keeps the last 7 days. The bell tells when that fails.

The **Backups** page lists them. There you can:

- **Back up now**. The last 7 backups made by hand or before a restore are kept, beside the daily ones.
- **Download** one as a ZIP file. It asks for the admin password, because the file opens every saved key.
- **Delete** one, or several with the select button. Today's daily backup comes back within an hour.
- **Restore** one from the list, or a downloaded file. FreeRouter checks it, saves the state of now as a backup, restarts by itself and starts with the restored files. Running chats are cut off. The admin password and the sign-in stay as they are.


- Not in it: the admin password, session records, benchmark results, provider checks, and the `data/` folders of the providers.
- It is on the same disk. Download one now and then, and keep it private.
- To restore when the web UI does not start: stop FreeRouter, copy the files of one day into `data/`, delete `data/settings.db-wal` and `data/settings.db-shm` if they are there, and start it.

## Settings

Keys, addresses, passwords and routing are set in the web UI and kept in `data/`. Secrets are encrypted with `data/secret.key`: back up the whole folder, because the saved keys are lost without that file.

Only these values can be set in this folder's `.env`, and all are optional:

| Variable | Default | Meaning |
|---|---|---|
| `SERVICE_PORT` | `29659` | FreeRouter's port |
| `SERVICE_BIND` | `0.0.0.0` | Bind address of every published port. A loopback address hides the stack from ServiceHub |
| `SERVICE_FRAME_ANCESTORS` | FreeRouter and ServiceHub on `scutiserver1.local` | Addresses that may show FreeRouter and the provider dashboards in a frame |

A value set here also overrides the same name in every provider's `.env`.

## Problems

- **A provider's page is empty in FreeRouter.** Open FreeRouter by a name listed in `SERVICE_FRAME_ANCESTORS`, add the address you use, or choose "Open in new tab".
- **An error says `secret.key` is missing or does not match.** Restore the right `data/secret.key`. FreeRouter does not overwrite the saved keys.
- **No tier is ready.** Run a benchmark. If the Models page says assignments expired, renew them from that warning, if the routes are still free.
- **FreeClaudeCode's admin page answers 403 on port 29657.** That is intended: it has no sign-in, so it is only available inside FreeRouter.
