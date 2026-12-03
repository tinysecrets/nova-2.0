# NOVA 2.0

NOVA is a conversational assistant dashboard with task management and a cloud-model adapter. The browser UI is hosted separately from any workstation/device-control agent.

## Quick start

```bash
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
export FREELLMAPI_API_KEY="your-key"
export NOVA_API_BASE_URL="https://<provider-supplied-openai-compatible-base-url>"
uvicorn app:app --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000`.

## Cloud model configuration

NOVA uses only the configured HTTPS cloud gateway. It does not call Ollama, local model servers, or workstation loopback addresses. See [DEPLOYMENT.md](DEPLOYMENT.md) and [.env.example](.env.example). Never commit real API keys.

## Tests

```bash
python -m unittest discover -s tests -v
```

## Current boundaries

- The model receives recent conversation turns as context.
- Task and conversation data still use local JSON files; Vercel's function filesystem is not durable. Configure a managed database before relying on production persistence.
- No shell, ADB, SSH, remote desktop, or phone-control capability is implemented here. Device control must be added as a separately authenticated, least-privilege service with explicit action approvals.
- Keep Vercel SSO protection enabled until application-level authorization covers the API and WebSocket endpoints.
