# Security Policy

## Supported Versions

| Version | Supported |
| ------- | --------- |
| 1.1.x   | Supported |
| 1.0.x   | Security fixes only |

## Reporting a Vulnerability

Please do not open public GitLab or GitHub issues for security vulnerabilities. Report issues privately to:

- **Maintainer**: Gautam Kumar Maurya ([User:Gkm563](https://meta.wikimedia.org/wiki/User:Gkm563))
- **Email**: `gkmwin563@gmail.com`
- **Subject**: `[SECURITY] CommonsFolio - <summary>`

## Security Safeguards Built Into CommonsFolio

- **Strict Path Containment**: `resolve_safe_static_path()` rejects null bytes, `.` / `..` segments, and symlinks resolving outside the static root via `os.path.realpath`.
- **Payload Caps**: `POST /api/impact-stats` and `/api/global-usage` enforce a 64 KB body cap (`413 Payload Too Large`) and bound each request to <= 40–100 titles.
- **XSS Mitigation**: Every dynamic filename, category, description, and username is escaped with `escapeHtml()`, and every hyperlink passes `safeHref()` (`http:`/`https:` only).
- **Read-Only Public APIs**: Queries strictly public Wikimedia Commons, XTools, and Wikimedia Mediarequests endpoints with explicit `User-Agent` and automatic retry backoff.
