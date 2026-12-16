# Recover a missed update

A community moderator merges a pull request. The bot posts the update, then loses its connection before confirming the message. Replaying the entire feed would announce the same change twice.

## A five-minute exercise

Install Python 3.11 or newer. From a checkout, run `python -m unittest discover -s tests`. The examples below use synthetic IDs and work offline.

```python
from coapi.framework.sync import feed_checkpoint, observation

before = {"cursors": {"events": "140", "releases": "21"}}
poll = {"gaps": ["events"], "cursors": {"releases": "22"}}
partial = feed_checkpoint(before, poll)
assert partial["cursors"] == {"events": "140", "releases": "22"}

# The next poll found 140. Wait for the outstanding message receipt.
progress = {"cursors": {"events": "155"}}
hold = feed_checkpoint(partial, progress, pending=1)
assert not hold["current"]
assert feed_checkpoint(hold, progress)["current"]

# An old success describes the last observation only.
assert observation(100, 900, now=1000)["status"] == "STALE"
```

## Connect an adapter

1. Validate the repository number and name with `repository_identity`. A repository can change owners or be replaced at the same address.
2. Call `coapi.community.activity.snapshot` with the previous cursors and a new progress dictionary. Supply the last contiguous timestamp as `after` in Unix seconds. A missing event cursor triggers a bounded search for pull request transitions. Releases and checks have separate feeds.
3. Keep event IDs in SQLite. Reserve before sending. Record the returned message ID and check the channel, author and rendered content. If the request timed out, reconcile it before any retry.
4. Pass the outstanding receipt count to `feed_checkpoint`. Save its result atomically after delivery. Missing history stays visible until the prior cursor is observed. If retention erased the only lower bound, record an operator-reviewed replacement baseline and keep the original gap in the incident history.
5. Use `check_revision` to compare a full commit with the tested revision. Compare your deployment to its package receipt separately.

## Troubleshooting

| Symptom | First check |
| --- | --- |
| A recent import is searchable only on one host | Compare the case fingerprint and the time of the last independent query. |
| A new repository shows an old backlog | Discard cached observations with a different repository number. |
| A bot went quiet | Check the last successful page and receipt before restarting a worker. A quiet channel can be healthy. |
| A download differs from the release | Verify its digest and tag commit before installing. |
| A notification repeats | Look for an unresolved reservation and a matching bot message. Avoid clearing delivery history. |

## Contribute a regression

Use a fictional repository and replace all user and channel identifiers. Add the smallest failed input, the expected recovery and a test that runs twice. Include the second run in your pull request so maintainers can verify that recovery leaves the system stable.
