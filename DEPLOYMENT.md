# NOVA deployment and configuration

## Runtime

The Vercel Python runtime discovers the FastAPI application through the root `app.py` entrypoint. The application is served as a Vercel Function; it is not a persistent workstation daemon.

## Required cloud model configuration

Set the following encrypted environment variables in the Vercel project before expecting AI replies:

- `FREELLMAPI_API_KEY`: a FreeLLMAPI key.
- `NOVA_API_BASE_URL`: the HTTPS OpenAI-compatible API base URL supplied by the FreeLLMAPI account/provider. Do not use `127.0.0.1` or `localhost` in Vercel.
- `NOVA_GATEWAY_MODEL`: optional; defaults to `auto`.

Optional: `NOVA_MAX_TOKENS` (default `2048`) and `NOVA_GATEWAY_TIMEOUT` (default `60`). Never put secrets in Git, frontend JavaScript, query strings, or logs.

## Persistence and device control

The current task and conversation stores are JSON files. Vercel Functions do not provide durable local storage across invocations, so this deployment is not a durable memory service. Connect a managed database/object store before treating tasks or conversation history as persistent in production.

This repository does not implement remote computer or phone control. Do not expose ADB, SSH, shell execution, or device-control endpoints publicly. Add an authenticated, least-privilege device agent on the user's own machines as a separate service, with explicit approval for destructive actions.

## Security

Keep Vercel SSO deployment protection enabled. Do not attach a public custom domain until application-level authentication and authorization have been implemented and tested for every API and WebSocket route. Do not deploy production until the gateway variables and persistent storage are configured.

## Verification

Run `python -m unittest discover -s tests -v` and deploy this branch as a Preview first. Verify `/`, `/api/tasks`, and a successful `/api/query` before considering production promotion.
