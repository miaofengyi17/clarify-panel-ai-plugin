# Security Policy

## Supported versions

| Version | Supported |
|---|---|
| 0.3.x | ✅ |

## Reporting a vulnerability

Please use a private security advisory:

https://github.com/miaofengyi17/clarify-panel/security/advisories/new

Include version, OS, reproduction, impact, and whether API keys or private
conversations may have been exposed.

## Scope

ClarifyPanel is a local gateway and desktop client. It has no backend and no
telemetry. Relevant areas:

- local HTTP gateway exposure;
- API key storage/logging;
- prompt injection from user or model text;
- XSS-equivalent rendering in the Tk UI (text escaping);
- upstream request injection;
- dependency vulnerabilities.

## Data handling

- Gateway binds `127.0.0.1` by default.
- Config and keys live in `~/.clarify_panel/config.json` as plain text.
- Logs do not contain keys.
- No data is sent to a ClarifyPanel server.
- Requests are forwarded to the upstream provider you configure.
- The protocol and answers are added to upstream model context.

## Recommendations

- Do not bind the gateway to `0.0.0.0` on an untrusted network.
- Do not commit `config.json`.
- Use a dedicated API key with spending limits.
- Review your AI provider's terms regarding automated prompt injection.
