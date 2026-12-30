# Looking outside the website

Do these in order. Stop a check that doesn't work after one retry, and list it under "What I couldn't see".

## The way to the first conversation

From `signals.md` and the pages: what is the main call to action, where does it lead, and how many steps and fields until a first conversation or a trial? Would a stranger know within a few seconds what this is, who it's for and why to believe it? Is there proof near the call to action? Note the exact words; you need them for the fix.

A tag that isn't in the static HTML may load later. Say "not visible", not "missing". The same goes for "none in static HTML".

Warnings from the AI crawler check can be false alarms: many sites reject fake crawlers and let the real ones in. Don't use one as evidence unless robots.txt says the same.

## AI answers

Write two files in the teardown folder.

`aeo/brand.json`:

```json
{"brand": "Acme Ledger", "aliases": ["Acme"], "domain": "acme.com", "competitors": {"Northwind Pay": "northwind.example"}}
```

List four to eight real competitors, found on comparison pages or through web search.

`aeo/prompts.md`, exactly six questions:

```
| id | prompt | type | words |
|---|---|---|---|
| p01 | how do marketplaces reconcile payouts from several payment providers | howto | buyer |
```

- Ask what a buyer would ask, in the language of their market. Never name the company.
- At least three describe the problem in the buyer's words (`buyer`); the rest name the category (`category`).
- Mix the types: `best`, `howto`, `persona`, `alternatives`, `vs`, `price`.

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/gtm_answers.py" <folder>
```

It usually takes one to four minutes; give the command a timeout of ten minutes (600000 ms). Report how many of the received answers named the company, how many cited its site, and who was named instead. Count against the answers received, not the six asked, and mention any that failed. Always add: "Claude only, one answer per question, so a direction and not a measurement."

If some questions failed, you can run the same command once more: it keeps the answers it has and only asks the missing ones. If the script says the Claude Code command isn't found, skip this check.

## Ads

Only with a browser tool, because ad libraries don't work without one. Don't accept cookies or log in.

- Meta: `https://www.facebook.com/ads/library/?active_status=active&ad_type=all&country=<CC>&q=<name>&search_type=keyword_unordered`
- Google: `https://adstransparency.google.com/?region=<CC>&domain=<domain>`

Note the start date, message and landing page for the company and two or three competitors. An ad live for 60 days or more is *long-running*: somebody keeps paying for it, which is a hint that it works, not proof. Under 14 days it is probably a test. Without a browser tool, skip this and call nothing long-running.

## Hiring and news

Web search: open roles, funding, new markets, new leadership, in the last twelve months. Roles show where they think the problem is. Three sales vacancies and few visitors is a different story from three sales vacancies and a full calendar.
