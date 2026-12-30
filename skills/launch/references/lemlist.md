# Launching with lemlist

Optional. Only for users who send with lemlist. Checked against its documentation on 23 December 2026.

- **Load:** each extra column becomes a variable, used in the text as `{{name}}`. Use the columns from `send.csv` (`subject_1`, `body_1`, and so on) as the content of the steps.
- **Already in this campaign:** the API refuses a person who is already a lead there; it doesn't update them ([source](https://developer.lemlist.com/api-reference/endpoints/leads/create-lead-in-campaign)). That check is per campaign, so check other running campaigns yourself.
- **Pause everything:** pause the campaign ([source](https://developer.lemlist.com/api-reference/endpoints/campaigns/pause-campaign)).
- **Pause one person:** pause the lead. Do it for all campaigns when they said no ([source](https://developer.lemlist.com/api-reference/endpoints/leads/pause-lead)).
- **Before the yes:** preview three leads in lemlist itself. An empty variable is easy to miss in a file.

Never put an API key in a file, a command or the brain. Buttons and settings change: when this page and the screen differ, trust the screen.
