# Scoring leads with your own data

A score is a prediction. Without a test against what really happened, it is an opinion with a number on it.

## Do you need one?

Yes, if there are more leads than people can look at, and you have at least a few dozen won and a few dozen lost leads with the details filled in. Otherwise use the one-sentence rule and come back later.

## Build it

1. **Two scores, not one.** Fit (who they are) and interest (what they did). One total lets a student who read everything look like a buyer.
2. **Take a few signals,** about three to five per score. Only ones you knew *before* the lead was won. "Had a demo" predicts winning because it is part of winning.
3. **Count each one.** Of the leads with this signal, how many became customers? And of the leads without it? Put it through the script, with won leads as the count:

   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/scripts/gtm_measure.py" compare --a 12 --a-total 60 --b 9 --b-total 180
   ```

   "No clear difference" means no points.
4. **Points in three sizes:** strong 3, some 1, against -3. Finer numbers suggest knowledge you don't have.
5. **Choose the limit** by how many leads sales can handle, starting from the top.
6. **Test on leads you didn't use** to build it, for instance the most recent quarter. Compare the win rate above and below the limit. No clear difference? Don't use the score.

## Keep it honest

- Opening an email isn't interest. Mail programs open messages by themselves.
- Someone who asks for a call skips the score.
- Interest gets old; fit doesn't. Let interest expire after about the length of your normal sales cycle.
- Don't score on personal traits such as age, gender or origin, or on stand-ins for them. Rules on profiling people differ per country.
- Check every quarter: are high scores still winning more often? Which wins had a low score? That second question teaches the most.
- Write down the version and the date. A score that changes silently makes last quarter impossible to compare.
