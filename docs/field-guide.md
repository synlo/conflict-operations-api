[Conflict Operations](../README.md) / Diagnostics

# From a duplicate vehicle to a verified package

A menu displays the same transport twice after an update. The row count alone cannot tell you whether two variants are intentional. Start with the resources behind those rows.

For gameplay diagnostics, see [native testing in Enfusion](native-testing.md). Run `python -m examples.patrol_trace` to try the [offline patrol exercise](ai.md#track-a-patrol-that-disappeared).

## Reproduce the problem

Run these commands from the repository root with Python 3.11 or later. The example IDs and byte counts are synthetic.

```sh
python -m coapi inspect examples/duplicate.json
python -m coapi inspect examples/candidate.json
python -m coapi compare examples/baseline.json examples/candidate.json
```

The first command deliberately returns exit code 1. Row 2 repeats a resource in the same category. The candidate contains just one registration. The comparison identifies the second provider as changed and confirms the order of shared providers stayed the same.

## Inspect a real installation

Make a local manifest using [the candidate](../examples/candidate.json) as a template. Each provider needs a 16-character hexadecimal ID. Add `requires` for its direct dependencies, `version` for comparison and `bytes` for size accounting. A missing size sets `sizeComplete` to false. The byte total sums declared sizes. A deduplicated player download can differ.

For each catalog row record a provider, resource ID, path and category. A resource can legitimately appear in two categories. One resource resolving to two different paths needs investigation. Confirm the mounted asset in Workbench before removing anything. The inspector works offline and cannot prove a texture renders.

## Check for regressions

```sh
python -m coapi triage before.log after.log
python -m coapi review-plan examples/review.json
```

Compare sessions that cover the same actions and duration. Review the first matching line locally. One incident can produce many matching lines. The report includes counts and line numbers and keeps raw excerpts private. The sample review assigns five checks across two waves with one writer. It generates a plan only. Pass results to `investigation.reconcile` with the same evidence identity. A completed review can still have blocking findings.

## Match the delivery to the build

```sh
revision=$(git rev-parse HEAD)
python -m coapi stamp build.zip 0.5.2 "$revision" > receipt.json
python -m coapi verify downloaded.zip receipt.json 0.5.2 "$revision"
```

These shell examples expect an existing build and its independently retrieved copy. Use a clean checkout and keep the original receipt in a trusted location. The hash detects changes to the bytes. It cannot identify who published a file. If verification fails, keep the previous deployment active and resolve the mismatch first.

For `inspect`, `compare`, `triage`, `review-plan`, `stamp` and `verify`, exit code 0 means the requested check completed without a flag. Code 1 denotes findings, a log regression or a receipt mismatch. Code 2 means the input needs attention.

## Learn from the incident

Initialize a [local notebook](ai.md#keep-a-local-notebook), then record a short, redacted observation with `python -m coapi record`. Include the build, the tested action, the observation and what remains unknown. Search for the signature before repeating a costly experiment. Review [the local API](operations.md#local-api) and [OpenAPI document](openapi.json) to connect your own tools.

## Trust boundaries

Keep identity proofs, support tickets, raw logs and donation records off public surfaces. Expire staff leases when membership cannot be refreshed. Access should end on unlink, revocation or expiry. Separate notification and donor roles from game permissions. The integration libraries require an authenticated game adapter and a verified payment provider before live use.

## Test a player link offline

Run `python -m unittest discover -s tests -p "test_community.py"` in a source checkout. The test creates an in-memory database, signs a sample identity, confirms the link from the same member, then exercises role loss and an outage. No Discord, payment or game account is used.

A real deployment needs three independently verified inputs.

1. **Discord identity.** Issue a private, short-lived challenge to the member. The same member must confirm it. Never accept an account ID typed into chat.
2. **Game identity.** The authoritative server signs its authenticated player ID, challenge, timestamp and random nonce. Bind the key to one server. A separate short-lived health receipt covers the identity and revocation checks. Accept it with `coapi.api.proofs.attestation` only on an authenticated transport.
3. **Role eligibility.** Reconcile the current staff roster. Apply a newer policy only after `active_leases` verifies its target, revision, lifetime and unique identities. An empty roster revokes access. An outage cannot extend an existing grant. Keep an independent expiry clock on the receiver.

For community support, the public page lists only opted-in aliases. Totals are rounded down in USD 10 increments and require five distinct supporters in each period. Treat the payment ledger as private. A supporter badge never authorizes a game role.

## Compare the menus a player actually opens

A station and a truck can each show two rows while one of them repeats a backpack
and omits the radio. Give each menu its own list of required IDs. Capture the IDs
after filtering, including duplicates. A separately observed search result can
be checked the same way.

```python
from coapi.framework.release import catalog_parity

required = {"station": ["pack", "radio"], "truck": ["radio"]}
seen = {"station": ["pack", "pack"], "truck": ["radio", "toolkit"]}
result = catalog_parity(required, seen)
assert result["issues"]["station"]["missing"] == ["radio"]
assert result["issues"]["station"]["repeated"] == ["pack"]
```

IDs are compared without regard to case. Extra items outside the contract are
ignored. An absent menu is reported as unobserved, while an empty list records
that the menu opened with no rows. A pass confirms the required entries appeared
once each. Check transactions and player eligibility separately.

### Check the Player's Side of a Shared Action

A server can create a radio even when the Deploy button is disabled. Record the
prompt before the request, then check that the player sees the change and that
the server finishes activation. Keep each side of a test tied to one build and
one run.

```python
from coapi.framework.release import replicated_action

common = dict(build="preview-3", run="pair-7", connected=True)
server = dict(**common, accepted=True, active=True)
client = dict(**common, shown=True, enabled=False, replicated=True)
assert replicated_action(server, client, expected_build="preview-3") == "check-availability"
```

A verified result covers the observations supplied. A simulated account still
needs a separate signed-in check. No player names or account IDs are needed.
