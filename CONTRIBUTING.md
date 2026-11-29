# Contributing

- Work on a branch and open a pull request.
- Run `ruff check .` and `pytest` before you push.
- Run `python scripts/check_sensitive.py` before you push. Sample data must stay fictional.
- Step-by-step user guides (`docs/user-guide.md`, guide PDFs) are kept out of the repository on purpose and are
  listed in `.gitignore`. Technical docs (data format, logic) belong in `docs/`.
- `scripts/check_sensitive.py` reads a private, git-ignored `.sensitive-words` file (one word per line) for names
  that must never be published.
