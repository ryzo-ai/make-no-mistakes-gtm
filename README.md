<img src="art/core.svg" alt="Make No Mistakes GTM" width="640">

# Make No Mistakes GTM by Ryzo

Find the one thing holding back your growth, and get one finished fix. A Claude Code plugin.
First version: expect rough edges.

## Install

You need [Claude Code](https://code.claude.com/docs) and Python 3.9 or later. No API keys and no extra account. In Claude Code, type these one at a time:

```
/plugin marketplace add ryzo-ai/make-no-mistakes-gtm
/plugin install gtm@make-no-mistakes-gtm
/reload-plugins
```

Or from a terminal:

```bash
claude plugin marketplace add ryzo-ai/make-no-mistakes-gtm
claude plugin install gtm@make-no-mistakes-gtm
```

Open an empty folder for your company, start Claude Code there, and type `/gtm:start your-domain.com`. What it learns is saved in that folder.

Claude Code may ask permission to run the plugin's own scripts, also again after you answer a question. Without a yes, the teardown can't finish its checks.

## Choose your industry first

The first question is what you're growing. Pick the closest one: every skill then uses that guide. You can change it with `/gtm:industry`.

| Choose | If you | Example |
|---|---|---|
| `b2b-services` | sell expertise to companies | agency, consultancy, IT firm |
| `b2b-software` | sell software to companies | SaaS |
| `mobile-apps` | want people to install and keep using an app | subscription app |
| `innovation` | test something new inside a larger company | corporate venture |

**Between two?** Choose the one that should bring most new revenue this year. **None fits?** Carry on without a guide. The general advice was written mostly for selling to companies, so question it more.

With `innovation` you can start from an idea instead of a website: `/gtm:start "your idea"`.

B2B services have six skills of their own and mobile apps have four. Paywalls and prices don't have one yet. Most other skills were written for selling to companies.

## Skills

Ask in your own words, or type the command, such as `/gtm:copy`.

### Find the bottleneck

| Skill | What it does |
|---|---|
| [`start`](skills/start/SKILL.md) | Start here: find what holds back growth, or get one next step |
| [`industry`](skills/industry/SKILL.md) | Choose the guide that fits your kind of business |
| [`teardown`](skills/teardown/SKILL.md) | Name one bottleneck from public pages and build one fix |

### Know who and what

| Skill | What it does |
|---|---|
| [`brain`](skills/brain/SKILL.md) | Build, correct or read what the plugin knows about your company |
| [`icp`](skills/icp/SKILL.md) | Decide which companies to sell to, and which not |
| [`problems`](skills/problems/SKILL.md) | Find real market problems, with quotes and sources |
| [`interviews`](skills/interviews/SKILL.md) | Plan customer interviews that can prove you wrong |
| [`message`](skills/message/SKILL.md) | Design the main message and its pillars |

### Plan and target

| Skill | What it does |
|---|---|
| [`campaign`](skills/campaign/SKILL.md) | Plan one campaign, with the result you expect |
| [`list`](skills/list/SKILL.md) | Build, score and rank a list of target companies |
| [`research`](skills/research/SKILL.md) | Find dated, sourced facts about those companies |

### Write

| Skill | What it does |
|---|---|
| [`copy`](skills/copy/SKILL.md) | Write pages, posts and calls to action |
| [`edit`](skills/edit/SKILL.md) | Make a text sound human, or shorter |
| [`review`](skills/review/SKILL.md) | Critical check before it goes out |

### Advertise

| Skill | What it does |
|---|---|
| [`google-ads`](skills/google-ads/SKILL.md) | Plan, build and audit Google Ads |
| [`meta-ads`](skills/meta-ads/SKILL.md) | Plan, build and audit Facebook and Instagram ads |
| [`linkedin-ads`](skills/linkedin-ads/SKILL.md) | Plan, build and audit LinkedIn Ads |
| [`ad-creative`](skills/ad-creative/SKILL.md) | Ad ideas and texts, with every length checked |

### Reach out

| Skill | What it does |
|---|---|
| [`email`](skills/email/SKILL.md) | Write outreach emails and follow-ups from facts |
| [`sending-setup`](skills/sending-setup/SKILL.md) | Check the domain and mailboxes you send from |
| [`launch`](skills/launch/SKILL.md) | Last check, small first batch and stop rules |

### Sell

| Skill | What it does |
|---|---|
| [`crm-audit`](skills/crm-audit/SKILL.md) | Check whether your CRM can be trusted |
| [`crm-plan`](skills/crm-plan/SKILL.md) | Design a CRM setup before anyone builds it |
| [`lead-flow`](skills/lead-flow/SKILL.md) | Agree what a lead is and who gets it |
| [`pipeline`](skills/pipeline/SKILL.md) | Define deal stages and find stuck deals |
| [`forecast`](skills/forecast/SKILL.md) | Estimate what will close, as a range |

### Sell a service

| Skill | What it does |
|---|---|
| [`offer`](skills/offer/SKILL.md) | Turn a service into something people can buy |
| [`referrals`](skills/referrals/SKILL.md) | Ask the right people for an introduction |
| [`founder-posts`](skills/founder-posts/SKILL.md) | Turn what you know into posts |
| [`discovery-call`](skills/discovery-call/SKILL.md) | Prepare a first call, or turn notes into a next step |
| [`proposal`](skills/proposal/SKILL.md) | Write or check a short proposal |
| [`renewals`](skills/renewals/SKILL.md) | Keep clients and spot risk early |

### Grow an app

| Skill | What it does |
|---|---|
| [`store-page`](skills/store-page/SKILL.md) | Improve your App Store and Google Play page |
| [`app-tracking`](skills/app-tracking/SKILL.md) | Decide what to measure and check that it arrives |
| [`app-ads`](skills/app-ads/SKILL.md) | Ads that bring users who stay |
| [`app-retention`](skills/app-retention/SKILL.md) | Find where users drop off, and what to change |

### Measure and improve

| Skill | What it does |
|---|---|
| [`tracking`](skills/tracking/SKILL.md) | Check the measurement before a campaign starts |
| [`test`](skills/test/SKILL.md) | Design an honest A/B test, or read one |
| [`measure`](skills/measure/SKILL.md) | Compare results with what you expected |
| [`attribution`](skills/attribution/SKILL.md) | Find out where customers really come from |
| [`learn`](skills/learn/SKILL.md) | Turn results into better choices, with your yes |

## How it works

**One memory.** Every skill reads `brain/`, and most add to it: plain Markdown files in your own project. Each fact has a source, a date and a status.

**It learns from results.** You write down what you expect before a campaign starts. Afterwards the plugin compares that with what happened, tells you when there is too little data, and proposes changes. Nothing changes without your yes.

**The teardown gets a second opinion.** A separate Claude that hasn't seen the reasoning tries to prove it wrong. After two failed rounds it stops and asks you.

**Nothing goes out by itself.** No skill sends, publishes, spends or changes an account without your yes for that step.

**Check before you use it.** This is a first version, and it can be wrong. Read what it makes before you send or publish it.

## Keep your data out of public places

`brain/`, `teardowns/` and exports from your CRM hold information about your company, and sometimes about people. The files are saved in your own folder, and Claude reads them like any other file in Claude Code. Don't commit them to a public repo.

## Contributing

Found a mistake or something that doesn't fit your market? [Open an issue](https://github.com/ryzo-ai/make-no-mistakes-gtm/issues) or a pull request. See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

[MIT](LICENSE). Third-party code and credits are in [THIRD_PARTY.md](THIRD_PARTY.md).
