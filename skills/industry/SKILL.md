---
name: industry
description: Choose the industry guide that fits your company, so every other skill gives advice for your kind of business. Use for "which industry am I", "we're an agency", "we have a mobile app", "we're testing a new venture", "change our industry", or before the first teardown.
argument-hint: "[b2b-services, b2b-software, mobile-apps or innovation]"
allowed-tools: Bash(python3 "${CLAUDE_PLUGIN_ROOT}/scripts/gtm_brain.py" *) Bash(python3 ${CLAUDE_PLUGIN_ROOT}/scripts/gtm_brain.py *) Read
---

# Industry

Input: `$ARGUMENTS`

One choice, saved once. After that every skill reads the matching guide first. An agency and a mobile app can have the same bottleneck and need a different fix.

## Brain

Reads: `brain/company.md`
Writes: `brain/company.md`

## 1. Choose

If the input or a `[confirmed]` fact already makes it clear, say which guide fits and why, and go to step 2. Otherwise ask one question:

> **What are you growing?**
> 1. **B2B services:** you sell expertise, such as an agency, consultancy or IT firm (`b2b-services`)
> 2. **B2B software:** companies pay for your software (`b2b-software`)
> 3. **A mobile app:** consumers install it from an app store (`mobile-apps`)
> 4. **Something new inside a larger company:** a venture or idea you're testing (`innovation`)
> 5. **None of these**

- **Two fit:** pick the one that should bring most new revenue this year. A software company that also sells projects is `b2b-software`.
- **None fits:** save nothing. Say that the general advice was written mostly for companies selling to companies, so they should question it more. Don't force a guide.
- **Nobody there to answer:** don't guess. Save nothing and carry on without a guide, and say so.

## 2. Save it

Write this to a temporary JSON file with the Write tool, with the chosen name:

```json
[{"file": "company.md", "section": "Market", "text": "Industry guide: b2b-services", "source": "user", "status": "confirmed"}]
```

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/gtm_brain.py" add --from <file>.json
```

If another guide was chosen before, add that line again with status `wrong` in the same file. Only one may be `[confirmed]`.

## 3. Show what changes

Read `${CLAUDE_PLUGIN_ROOT}/guides/industries/` plus the chosen name and `.md`. Tell them in two or three sentences what will be different for them, and which skill comes first. If another skill sent you here, go back to it now.
