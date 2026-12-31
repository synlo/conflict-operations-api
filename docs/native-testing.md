[Conflict Operations](../README.md) / [Workbench guide](reforger.md) / Native testing

# Did the game run the code you meant to test?

**Field notes · December 31, 2026**

These observations come from private diagnostic build **2.5.57** of Conflict Operations for Arma Reforger. They describe individual tests in Enfusion. Workshop publication and live deployment are separate checks.

## Follow one patrol from deferral to spawn

The campaign loaded **238 ambient patrol points** and recorded **zero native evaluations**. The test scenario lacked the required AI flags. After correcting the scenario, testers recorded **30,381 native evaluations** and **93 near contacts** across three unequal workloads. Before tuning spawn rules, check that the engine evaluates the points. Then match each near contact to a specific patrol.

| Pressure | What the test showed | What to check next |
| --- | --- | --- |
| Severe | 15/15 patrols deferred and later spawned on approach. | Repeat with a second observer already nearby as a control. |
| Early (80–124 active AI agents) | Replay revealed two deferrals the tracker missed. | Return is still pending for both. Follow each site through the approach. |

| Diagnostic setup | Peak active AI | Native patrol evaluations | Median server FPS | 10th percentile FPS |
| --- | ---: | ---: | ---: | ---: |
| AI spawning disabled | 107 | 0 | 52.6 | 45.3 |
| Campaign spawning enabled | 229 | 9,241 | 26.3 | 23.9 |
| Revised test locations | 184 | 10,312 | 33.9 | 29.3 |
| 72 assigned AI | 164 | 10,828 | 40.9 | 35.8 |

The last run illustrates why counting the AI you placed is insufficient. A scenario with 72 assigned agents reached **164 active agents** with ambient activity. Log the active count at each decision. A peak at a different time cannot tell you which pressure rule was active.

To repeat the check in your own scenario, keep a timestamped record for one run, patrol site and generation. Give a replacement at the same site a new generation.

1. Start about **520 m** away. Record the pressure, the native decision and the distance to every eligible observer. Another player may already be close enough to trigger a spawn.
2. After a deferral, approach to **250 m**. Record when the observer enters range and when the engine creates the group. These distances describe the test route.
3. Require deferral, approach and spawn in that order for the same site and generation. If the capture ends early or the generation changes, leave the original return open. Compare the ordered events with the tracker's totals.

Compare the [interactive patrol case](https://synlo.github.io/conflict-operations-api/#patrol) with the [synthetic patrol example](../examples/patrol_trace.py) from the repository root with Python 3.11 or later.

```sh
python -m examples.patrol_trace
```

Read `cases.partial` first. The tracker missed both deferrals. Two nearby spawns look like a match until you check Quarry. Generation 1 spawned, while generation 2 was deferred. In `cases.complete`, generation 2 spawns later and both returns match. The `disabled` case has no deferrals and stays inconclusive. The [Python field guide](field-guide.md) covers checking your own inputs offline.

The sample accepts `spawn-near` as an input. Your in-game test still needs to establish proximity and motion. Preserve measurements for each observer before labeling a spawn.

## Check a silent weapon callback

In **26 intervals**, ammunition decreased and an impact attributed to the weapon occurred within two seconds, yet the callback stayed silent. Log ammunition before and after each shot, the firing vehicle and seat, the impact source and the callback time. A second shooter can make timing alone misleading.

At the BTR-70 gunner position, the diagnostic could observe **zero muzzles**. Record that limit and check ammunition and impacts independently. The empty result cannot establish a gun failure. If a script or API reference suggests another callback, test it against a known shot before relying on it.

During the lightweight run, the M113 and BMD-2 accounted for all ten corroborated firing intervals. Mount listeners on the weapon, turret, gunner and vehicle separately. Count incoming events before filtering and refresh the listeners when a crew member or weapon changes. For movement tests, record positions during the measured combat window. A crew might drive into position during setup and stay parked throughout the fight.

## Separate refit and protection tests

In the earlier 2.5.56 diagnostic, the M270 MLRS fired all 12 original rockets. Buying six more cost six supplies, but the first trigger after refitting failed. The gunner and server disagreed about the selected pod. Waiting four extra seconds and changing client selection both failed to restore that shot.

In 2.5.57 the M270 fired its first shot after one paid refit. Record the charge and ammunition change, then test a second shot and repeat the refit. Each step can fail independently.

Inside one protected main operating base (MOB), the occupied M270 denied **15/15** tested fire inputs. Try the same vehicle and crew outside the protected area as a control. Repeat at another HQ before extending the finding to other locations.

## Trace a real player's input

We used Workbench analysis to identify input and widget functions worth observing. A name found during static analysis suggests a place to look. A runtime trace tells you which path a particular press actually took. Start with a known working button, then compare the failing control under the same focus and ownership conditions.

Holding a control reached a diagnostic callback. The production handler also rejected a request made without staff privileges. Each observation answers a different question. An ownerless panel leaves no authenticated player to follow through the request. Open the panel with a signed-in player and [trace the action](reforger.md#trace-a-player-action) in one run.

1. Verify focus and ownership. Press and release once, then count production callbacks and outgoing requests. Expect one of each.
2. Match that request to the server's authorization decision. For an allowed action, verify the server change and read the result back on the client. For a denial, check that state stayed unchanged.
3. Repeat on each physical console you intend to support. Record the platform and input device separately. A controller on a PC covers only that PC setup.

For Game Master and Event Manager, test each role without administrator privileges. Compare a rain button with a separate command. Check server and client readings at 0%, 25%, 50% and 80%, and sample throughout a ten-second hold at 80%. Revoke the role and confirm that another request cannot change the weather. The private tests above leave authenticated staff controls open.

## Keep the build and the observation together

Two QA tools still selected an earlier build while the server tests used 2.5.57. Checking the checkout and fingerprint at startup caught the mismatch. Save the engine version, package fingerprint, ordered addons, test version and run ID together. After an interruption, keep the partial record and its stop reason. Rerun the missing trial and retain earlier complete trials only when their relevant inputs still match.

The private runner uses Rust to supervise test processes and monitor memory. It completed three rendered refit experiments on a 16 GB laptop by running one heavy workload at a time and deferring competing jobs. Smaller test worlds let us isolate a single system. Keep runs limited by memory pressure out of FPS comparisons. The examples here run offline in Python.

## Compare FPS under matched workloads

The three patrol workloads above cannot establish an FPS gain. Pair baseline and candidate runs using the same seed, engine, addons, layout, orders and measurement window. Check actual character counts, occupied seats, rounds fired, moving vehicles and vehicle shots with [`compare_replays`](../coapi/framework/frame_compare.py). Report unmatched runs separately.

The private project requires **six paired seeds** and a gain of **at least 5%** in either median or 10th-percentile server FPS. The other metric may fall by **at most 3%**. For example, a 6% median gain with a 4% drop at the 10th percentile misses the target. The [five-minute server comparison](../game/everon/README.md#compare-fps-without-sharing-player-logs) uses its own review rule.
