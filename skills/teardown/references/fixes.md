# Building the fix

One fix, finished, in `fix/`. Someone should be able to use it today.

**It must act on the cause you named.** Ask: if they put this live tomorrow, does the bottleneck move? If your own report says that this kind of fix isn't enough, build another one. The table shows the usual files; when the cause asks for something else, such as a new first step, a setup guide or a message, build that.

| Bottleneck | Files in `fix/` |
|---|---|
| Traffic: AI answers or search | `page-plan.md`: five pages, each with the buyer's question, who gets named now, and what the page must say. Plus `page-<topic>.md`: the most important one, fully written. |
| Traffic: missing from the lists and comparisons that AI answers quote | `lists.md`: each page with its address, who is on it, what it takes to be added and how to reach the owner. Plus `messages.md`: the request to each owner, ready to send. |
| Traffic: outbound | `target-accounts.md`: ten real companies that fit, each with a public reason to contact them now and its source. Plus `outreach.md`: the idea you're testing and the first message. |
| Traffic: paid | `ad-concepts.md`: three concepts with angle, text, headline, call to action, landing page and what to measure. |
| Conversion | `hero.md`: the new headline, subhead, call to action and proof, with the reason for each. Plus `hero.html`: a mock of that section. |
| Follow-up or sales capacity | `follow-up.md`: who picks up what, how fast, what happens when nobody does. Plus `messages.md`: the first messages. |
| Retention | `risk-list.md`: the signs a customer is leaving, and who acts on each. Plus `win-back.md`: one message. |

## Rules

- Write in the company's language and in its own words. For the user's own company, use `brain/language.md` and follow `brain/guardrails.md`. For another company (`--other`), use only its public pages, never the brain.
- Use only facts from their pages, or for the user's own company also the brain and what the user told you. Never invent a customer, quote, result or feature.
- Where something is needed that you don't know, write **[fill in: ...]**. Use this rarely; a fix full of gaps isn't finished.
- **Pages for AI answers and search:** answer the question in the first two sentences. Compare honestly, including when a competitor is the better choice. Link every claim about a competitor to its source, and give a limit with its scope: "scheduled runs at most hourly" isn't "runs at most hourly". Aim for 600 to 1,000 words.
- **Target accounts:** companies only, no names or contact details of people. Every reason has a link you opened.
- **Ads:** if you saw long-running ads (live for 60 days or more), say which one each concept builds on. If not, say the concepts are based on the company's own message, and don't call any ad proven. Keep to the platform's text limits.
- **Steps you couldn't try yourself**, such as commands or settings: say so above them, and say what to test first.
- **HTML mocks:** one self-contained file with the CSS inside, readable on a phone. No scripts, no outside images or fonts. Escape any text copied from a website.
- **Messages:** short, plain and specific. No fake familiarity.

Finish the fix with two lines: how to put it live, and the one number to watch with the date to look at it.
