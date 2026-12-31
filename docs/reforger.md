[Conflict Operations](../README.md) / Mod development

# Arma Reforger modding with Enfusion Workbench

Start with a small, isolated addon. A player says a faction switch was rejected, a vehicle appeared twice or the game stuttered. Each question needs a different observation. Use the public examples to narrow it down before you load a full mission.

[Official samples](https://github.com/BohemiaInteractive/Arma-Reforger-Samples) · [Reforger Script API](https://community.bistudio.com/wikidata/external-data/arma-reforger/ArmaReforgerScriptAPIPublic/index.html) · [Offline AI tasks](ai.md) · [Python field guide](field-guide.md)

[Read the native test results](native-testing.md) for three common surprises in Arma Reforger. A loaded patrol may never run, a shot can leave no callback and a visible control can lack a player owner.

## Run your first check

1. Open Arma Reforger Tools and create a test addon with just the base game. [Bohemia's first scripting exercise](https://community.bistudio.com/wiki/Arma_Reforger%3AScripting_First_Steps) covers setup.
2. Copy the five Enforce Script files linked below into the addon's `Scripts/Game` directory. Keep the test isolated so the budget class cannot collide with another definition.
3. Compile in Workbench. In a local game script method that runs once, call the following checks and inspect the script log.

```c
Print(COExample_Checks.Run());
Print(COExample_Duty.Check());
Print(COExample_FrameWindow.Check());
```

Expect three true results for the bundled examples. If a class fails to load, confirm the active project and script directory before changing any rule. These local decisions cannot establish live membership, server performance or a multiplayer result.

| Enforce Script | What to try |
| --- | --- |
| [Team balance](../game/everon/COExample_Balance.c) | Start at 10 US and 6 USSR. A new US join increases the gap. A US player switching to USSR narrows it by two. |
| [Optional work](../game/everon/COAPI_OptionalWorkBudget.c) | Feed one 50 FPS reading a second from 0 through 5 seconds. Check the level after a gap longer than five seconds. |
| [Checks](../game/everon/COExample_Checks.c) | Put a breakpoint on the first failing condition to see which input diverged. |
| [Duty](../game/everon/COExample_Duty.c) | Set the expiry equal to the current time. The example rejects the expired grant. |
| [Frame window](../game/everon/COExample_FrameWindow.c) | Observe what happens when a single long frame crosses two reporting boundaries. |

## Trace a player action

A player selects a control and sees no change. Keep the build, test run and action together. Observe each step before you decide where a failure occurred.

| Step | Capture | If missing, check |
| --- | --- | --- |
| Display | Widget visible, enabled and focused | Panel readiness, eligibility and overlay focus |
| Input | Press and release reached the target | Input device, menu focus and current bounds |
| Handler | Exactly one production callback | Event binding and double registration |
| Authority | Server received the request and made an access decision | Controller ownership and authorization |
| Result | Server applied the change and the observing client read it back | Replication, stale displays and competing overrides |

Also try a disabled control. Confirm delivery of the input attempt independently before interpreting zero callbacks. A direct call to a handler can test logic but skips physical input.

For a smaller offline exercise, run `python -m examples.field_lab --case input`. The [public helper](../coapi/framework/release.py) evaluates reported flags for one build and run. The [tests](../tests/test_contracts_02.py) include incompatible peers and missing observations.

## Compare performance

```sh
python -m coapi.framework.frame_compare examples/frame-blocks.json
python examples/frame_windows.py
```

The first command compares five-minute **server** observations. The second reports separate **client** timing intervals around a transition. Compare like with like. If the mission, population or battle changed, preserve that difference in the report. [Read the matching tolerances and data format](../game/everon/README.md#compare-fps-without-sharing-player-logs).

## Find the right reference

These links open Bohemia's public resources. Check signatures against your installed version and keep changes in your own addon.

| Task | Documentation or example |
| --- | --- |
| Start a mod or change a script | [Sample mod](https://github.com/BohemiaInteractive/Arma-Reforger-Samples/tree/main/SampleMod_Main) · [Modded script](https://github.com/BohemiaInteractive/Arma-Reforger-Samples/tree/main/SampleMod_ModdedScript) |
| Work with factions and vehicles | [New faction](https://github.com/BohemiaInteractive/Arma-Reforger-Samples/tree/main/SampleMod_NewFaction) · [Modded vehicle](https://github.com/BohemiaInteractive/Arma-Reforger-Samples/tree/main/SampleMod_ModdedCar) |
| Inspect a UI event | [Widget event handler](https://community.bistudio.com/wikidata/external-data/arma-reforger/EnfusionScriptAPIPublic/interfaceScriptedWidgetEventHandler.html) · [Button component](https://community.bistudio.com/wikidata/external-data/arma-reforger/ArmaReforgerScriptAPIPublic/interfaceSCR__ButtonBaseComponent.html) |
| Extend the editor | [Plugin tutorial](https://community.bistudio.com/wiki/Arma_Reforger%3AWorkbench_Plugin_Tutorial) · [Workbench plugin sample](https://github.com/BohemiaInteractive/Arma-Reforger-Samples/tree/main/SampleMod_WorkbenchPlugin) |
| Investigate a slow script | [Script profiling](https://community.bistudio.com/wiki/Arma_Reforger%3AScript_Profiling) · [Development executables](https://community.bistudio.com/wiki/Arma_Reforger%3ADevelopment_Executables) |
| Repeat a gameplay test | [Autotest Framework](https://community.bistudio.com/wiki/Arma_Reforger%3AAutotest_Framework) · [World Editor](https://community.bistudio.com/wiki/Arma_Reforger%3AWorld_Editor) |

## Share a useful result

Give the game and Workbench versions, the minimal addon, steps, expected outcome and actual observation. Say whether you tried a separate client and which input device you used. Share synthetic inputs and redacted summaries only. [Contribute a regression](../CONTRIBUTING.md) or [open a tools issue](https://github.com/synlo/conflict-operations-api/issues/new?template=bug_report.md).
