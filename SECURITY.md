# Security Policy

## Supported Versions

| Version | Supported |
|---------|-----------|
| 1.x     | Yes       |
| < 1.0   | No        |

## Reporting a Vulnerability

Star Freight is a single-player offline game with no network features,
no telemetry, no user accounts, and no data collection.

If you find a security vulnerability in the engine, RPC bridge, save parser,
build tooling, or packaging:

1. **Do not** open a public issue.
2. Report privately via [GitHub Security Advisories](https://github.com/mcp-tool-shop-org/star-freight/security/advisories/new) or email **64996768+mcp-tool-shop@users.noreply.github.com**.
3. Include a description of the issue, reproduction steps, affected version or commit SHA, and potential impact.

### Response Timeline

| Stage | Target SLA |
|-------|------------|
| Acknowledge report | Within 48 hours |
| Triage and severity assessment | Within 7 days |
| Release remediation / advisory | Within 30 days |

## Threat Model

- **No network access**: Game runs entirely offline (local CLI, TUI, and stdio JSON-RPC bridge).
- **No secrets**: No API keys, tokens, or credentials are read, stored, or transmitted.
- **No telemetry**: No usage data leaves the user's machine.
- **No user accounts**: Save files and scenario manifests are local JSON files validated before deserialization.
- **Dependencies**: Locked via `uv.lock` (Python: Typer, Rich, Textual) and `site/package-lock.json` (Astro docs site), audited in CI.
