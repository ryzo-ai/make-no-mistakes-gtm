# Contributing

Issues and pull requests are welcome.

## Before you open a pull request

```bash
python3 -m unittest discover -s tests
python3 scripts/gtm_lint.py
```

Both must pass. Python 3.9 or later, no packages to install.

## Rules for a skill

- One folder per skill: `skills/<name>/SKILL.md`, fewer than 250 lines. Longer material goes in `references/`.
- Say in `description` what it does and which requests should start it.
- Say which `brain/` files it reads and writes.
- Give every fact about a platform, law or price a link to its source. Mark the rest as advice.
- Say which country, currency or tool something applies to. Don't present one market's rule as universal.
- Nothing sends, publishes, spends or changes an account without the user's yes for that step.
- Add the skill to the table in the README and to the list in `tests/test_lint.py`.

## Keep it general

Use made-up companies such as `acme.com` in examples and tests. Never add names of customers, people, email addresses, keys, exports or results from a real account. This also applies to issues: remove them before you paste a report.
