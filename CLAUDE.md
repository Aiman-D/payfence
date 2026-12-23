# Working on PayFence

- Every commit is authored by the repository's owner, with their own Git identity. Never add `Co-Authored-By` lines, AI attribution or session links to commits or pull requests.
- `payfence/check.py` decides about money. It must never call an AI or read text from a shop page.
- Results are real or they aren't there. Nothing in `bench/results` or `payfence/data/recordings` is written by hand.
- Never commit `.env` or testers' answers.
- Before a commit, run `ruff check . && pytest`, and `npm run build` in `web/`.
