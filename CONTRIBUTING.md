# Contributing to CommonsFolio

Thank you for contributing to **CommonsFolio**, an open-source Wikimedia Commons contributor portfolio, views, and impact explorer developed by **Gautam Kumar Maurya** ([User:Gkm563](https://meta.wikimedia.org/wiki/User:Gkm563)).

---

## Code of Conduct

All participants agree to uphold the [Contributor Covenant Code of Conduct](CODE_OF_CONDUCT.md). Contact `gkmwin563@gmail.com` to report any concern.

---

## Local Development Setup

1. Clone from Wikimedia GitLab or GitHub:
   ```bash
   git clone https://gitlab.wikimedia.org/toolforge-repos/commonsfolio.git
   # Or GitHub mirror:
   # git clone https://github.com/gkm563/commonsfolio.git
   cd commonsfolio
   ```
2. Create and activate a Python virtual environment:
   ```bash
   python -m venv venv
   source venv/bin/activate  # PowerShell: .\venv\Scripts\Activate.ps1
   ```
3. Install dependencies and run tests:
   ```bash
   pip install -r requirements.txt
   python test_explorer.py
   ```
4. Start the local server:
   ```bash
   python app.py
   ```
   Open `http://127.0.0.1:8788/`.

---

## Static & Public Assets Sync

Because `public/` mirrors `static/` for Vercel CDN serving while `app.py` serves locally and on Toolforge, keep edits in `static/` mirrored into `public/` before committing.

## Commit Style

Use imperative, <= 72-character commit subjects with wrapped body lines (<= 72 characters) and include `Co-Authored-by:` trailers when collaborating.
