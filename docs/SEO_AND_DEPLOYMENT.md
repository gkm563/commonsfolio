# CommonsFolio Deployment & SEO Operations Guide

## 1. Wikimedia Toolforge Production (Primary)

**Production URL:** `https://commonsfolio.toolforge.org/`  
**Canonical Toolforge Git:** `https://gitlab.wikimedia.org/toolforge-repos/commonsfolio`

### Toolforge Shell Setup
```bash
ssh <shell-user>@login.toolforge.org
become commonsfolio
cd ~/www/python/src

# First-time clone & venv setup
git clone https://gitlab.wikimedia.org/toolforge-repos/commonsfolio.git .
webservice python3.11 shell
python3 -m venv ~/www/python/venv
~/www/python/venv/bin/pip install -r requirements.txt
exit

# Run tests & restart live Kubernetes pod
~/www/python/venv/bin/python -m unittest test_analytics.py test_explorer.py
toolforge webservice python3.11 restart
toolforge jobs list
```

### Toolforge Directory Record (`toolinfo.json`)
`toolinfo.json` registers **CommonsFolio** on Toolhub with author `Gautam Kumar Maurya (Gkm563)`, MIT license, and production URL `https://commonsfolio.toolforge.org/`.

---

## 2. GitLab CI/CD Pipeline

`.gitlab-ci.yml` executes automated syntax verification, full unit/WSGI/HTTP tests (`test_analytics.py` + `test_explorer.py`), and frontend JavaScript syntax checks (`node --check`) on every push to Wikimedia GitLab.

---

## 3. Docker & Self-Hosted Container

```bash
docker compose up --build -d
# App serves on http://127.0.0.1:8788/
```

---

## 4. Vercel Mirror Setup

`vercel.json` maps static SEO routes, `public/*`, and `/api/*` endpoints directly to `app.py`. Whenever any file in `static/` changes, always mirror it to `public/` before deploying:

```powershell
Copy-Item -LiteralPath "static\*" -Destination "public\" -Force
vercel --prod --yes
```

---

## 5. Technical SEO & Discoverability Checklist

- **Canonical Host:** `https://commonsfolio.toolforge.org/` across `<link rel="canonical">`, `robots.txt`, `sitemap.xml`, `humans.txt`, and `llms.txt`.
- **Structured Data (`application/ld+json` `@graph`)**: `WebApplication`, `Person` (`Gautam Kumar Maurya` / `Gkm563`), and `FAQPage` parsed and validated in CI (`test_explorer.py`).
- **PWA & Icons**: `favicon.ico`, `favicon-16x16.png`, `favicon-32x32.png`, `apple-touch-icon.png`, and `site.webmanifest` served with `Cache-Control: public, max-age=3600`.
- **LLM & Crawler Indexing**: `llms.txt` summarizes endpoints, features, author attribution, and Toolforge URL cleanly for AI assistants and search crawlers.
