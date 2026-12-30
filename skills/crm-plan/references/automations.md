# Automations most B2B companies need

Pick what solves a problem you have. The names of triggers and actions differ per CRM; look them up in its help pages. Times and limits are yours to set, from your own numbers.

| Automation | Starts when | Does | What goes wrong |
|---|---|---|---|
| **Give a lead an owner** | a new lead comes in | assigns by your rules, tells the owner, makes a task | no rule matches and nobody owns it. Always have a fallback person |
| **Lead waits too long** | no reply within the agreed time | tells the owner, later a second person | counts nights and weekends; keeps warning after somebody replied by phone |
| **Meeting booked** | a booking comes in | finds the contact, tells the owner, stops outreach | the person books with another address and becomes a duplicate |
| **Deal goes quiet** | no activity for longer than normal in that stage | asks the owner for a next step or to close it | people log fake activity to silence it. Then the limit is wrong |
| **Lead isn't ready** | sales sends a lead back with a reason | sets a date to look again | without a reason you learn nothing |
| **Deal won** | the deal is marked won | hands over what was promised, stops sales messages | the handover holds a link instead of what was agreed |
| **Deal lost** | the deal is marked lost | asks for the reason | a list of ten reasons gets the first one clicked. Keep five |

## Before one goes live

- [ ] It has an owner and a sentence that says why it exists.
- [ ] You know which existing records it will touch on day one. Many tools offer to apply it to all of them.
- [ ] It can't start itself again, directly or through another automation.
- [ ] Tested on a made-up record: the normal case, an empty field, and one that should be skipped.
- [ ] You know how to switch it off, and who gets told when it fails.

## Good to know

HubSpot's own tools, such as imports, forms and workflows, only move a lifecycle stage forward. To go back you have to clear the value first ([source](https://knowledge.hubspot.com/records/use-lifecycle-stages)). Plan for that when sales can return a lead.
