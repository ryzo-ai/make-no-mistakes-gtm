---
name: brain
description: Build, correct or read the company brain, the Markdown files every go-to-market skill shares. Use for "update the brain", "what do we know about our customers", "add this to our context", "that's wrong, we sell to...", "import company-context.md", or after a call, a win, a loss or a campaign result.
argument-hint: "[what to add, correct or look up]"
allowed-tools: Bash(python3 "${CLAUDE_PLUGIN_ROOT}/scripts/gtm_brain.py" *) Bash(python3 ${CLAUDE_PLUGIN_ROOT}/scripts/gtm_brain.py *) Read
---

# Brain

Input: `$ARGUMENTS`

The brain is a folder of plain Markdown in the user's project. Every skill reads it, so one correction improves everything after it.

## Brain

Reads: `brain/company.md`, `brain/icp.md`, `brain/personas.md`, `brain/proof.md`, `brain/objections.md`, `brain/language.md`, `brain/messages.md`, `brain/sales.md`, `brain/guardrails.md`, `brain/decisions.md`, `brain/accounts/`, `brain/campaigns/`
Writes: `brain/company.md`, `brain/icp.md`, `brain/personas.md`, `brain/proof.md`, `brain/objections.md`, `brain/language.md`, `brain/messages.md`, `brain/sales.md`, `brain/guardrails.md`, `brain/decisions.md`, `brain/accounts/`, `brain/campaigns/`

## One fact per line

```
- [guess] Reconciles payouts for online marketplaces (source: https://acme.com, 2026-12-22)
```

- `guess`: found or worked out by Claude. `confirmed`: the user said it, or said it's right. `wrong`: the user rejected it; it stays so it doesn't come back. Never use a `[wrong]` line as a fact.
- The source is a web address, a file, a call, or `user`.
- Never write a number without the source it came from.

## Adding facts

1. Read the files you're about to change. Skip anything they already say in other words. If a new finding contradicts a `[confirmed]` fact, don't add it; tell the user about the difference.
2. Write the new facts to a temporary JSON file with the Write tool. Never pass fact text on the command line.

   ```json
   [{"file": "icp.md", "section": "Triggers", "text": "A failed audit", "source": "user", "status": "confirmed"}]
   ```

3. Add them and check the result:

   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/scripts/gtm_brain.py" add --from <file>.json
   python3 "${CLAUDE_PLUGIN_ROOT}/scripts/gtm_brain.py" check
   ```

Sections: `company.md` What we sell, Market, Pricing, Stage, How buyers reach us. `icp.md` Firmographics, Triggers, Not a fit. `personas.md` Buyers, Influencers. `proof.md` Customers, Results. `objections.md` Objections and answers. `language.md` Words customers use, Words we use. `messages.md` Main message, Pillars, Tried. `sales.md` Definitions, Stages, Rules, Numbers. `guardrails.md` Never say, Always check. `decisions.md` Bottlenecks, Decisions. One file per company in `accounts/`, one per campaign in `campaigns/` with Plan, Expected, Results, Learned.

## Correcting facts

- **The user says a guess is right:** add the same text with status `confirmed`. The line is upgraded.
- **The user says a guess is wrong:** add the same text with status `wrong`, source `user`. The line is marked. Then add the right version, if there is one, as `confirmed`, source `user`.
- **A confirmed fact changed over time:** add the new fact with its date. Remove the old one only if the user asks.
- Results and decisions are a history. Add to them; don't rewrite them.

## Importing an older context file

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/gtm_brain.py" import company-context.md
```

Works for `company-context.md` and `.agents/product-marketing-context.md`. Everything arrives as `[guess]`. Show the user what landed under "Imported, to sort" in `company.md` and help place it. The old file isn't changed.

## Answering questions

Answer from the files and name the file. Say which parts are guesses. If the brain doesn't know, say so; don't fill the gap.
