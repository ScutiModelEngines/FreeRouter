# FreeRouter

One address for every free model provider you host yourself. FreeRouter takes requests in the Anthropic Messages format, picks a free model that can do the job, and moves on to the next one when a provider is limited or down. The providers run beside it in the same Docker Compose stack.

| Provider | Port | Its page in FreeRouter |
|---|---|---|
| FreeLLMAPI | 29652 | `/dashboard/freellmapi` |
| OmniRoute | 29651 | `/dashboard/omniroute` |
| FreeClaudeCode | 29657 (API only) | `/dashboard/freeclaudecode` |
| OpenLLM (hosted by others) | none | `/dashboard/openllm` |

FreeRouter itself is on port **29659**.

## Start

You need Docker Compose 2.24 or newer.

1. Create `providers/freellmapi/.env` with `ENCRYPTION_KEY`. The folder has an `.env.example`. The stack does not start without it. Everything else has a default.
2. Start the stack:

   ```sh
   docker compose up -d --build
   ```

3. Read the setup code with `docker compose logs freerouter`, open `http://<host>:29659/setup` and set the admin password.
4. On **Connections**, save the key of each provider. The addresses are already right.
5. On **Benchmark**, choose the routes under Setup, preview and start the run under Plan, and watch it under Results. Well-known models and models with a tier or score in their provider's list get a tier by themselves; give others one with the add button of "Other named models" on **Models**, which lasts at most seven days. When assignments expire, the warning on **Models** renews all of them with no expiry; do that only if the routes are still free. A tier is ready once it has a tested route.
6. On **Keys**, create a client key. It is shown once.

## More

- [User manual](docs/manual.md): API calls, OpenAI apps, images and audio, routing, session records, settings, problems.
- [Technical documentation](docs/technical.md): how it is built, its data, deployment and development.
