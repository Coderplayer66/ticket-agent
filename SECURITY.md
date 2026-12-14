# Security Policy

## Supported Use

This repository is a demo project and is not presented as production-ready security infrastructure.

Even so, security issues are taken seriously, especially around:

- prompt injection and unsafe model behavior
- accidental exposure of customer or operator data
- unsafe outbound execution
- SMTP or Mailtrap credential leakage
- audit log or runtime state exposure

## Reporting a Vulnerability

Please do not open a public GitHub issue for sensitive security findings.

Instead, report the issue privately to the repository owner or maintainer with:

- a short description of the issue
- reproduction steps
- impact assessment
- affected files or endpoints
- suggested mitigation if available

## Sensitive Data

Never commit:

- `.env`
- API keys or SMTP credentials
- Mailtrap secrets
- real customer data
- local runtime database files

## Hardening Notes

If you deploy this project publicly, you should review at least:

- CORS settings
- SMTP credentials and sender policy
- Mailtrap configuration
- runtime settings persistence
- audit log retention
- LLM prompt and output safety behavior
