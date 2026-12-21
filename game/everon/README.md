# Everon development files

**Current published build in this snapshot** 2.5.27 · 21 December 2026

[Release notes](../../releases/2.5.27.md) · [Previous update](../../releases/2.5.26.md) · [Community license](../../LICENSE)

* [Frame windows](COExample_FrameWindow.c) count slow frames separately during each part of the first minute. Run the [Python example](../../examples/frame_windows.py) to compare samples without mixing timing formats.
* [Duty checks](COExample_Duty.c) illustrate time-limited access for a verified account. These examples use local test inputs and contain no production credentials or member records.

## Use the game code

These are selected first-party Enforce Script classes from the game project. Open a separate Workbench test addon with the base game loaded. Copy the three `.c` files to its `Scripts/Game` folder. Compile, then call `COExample_Checks.Run()` from a local game script. Expect `true`. Avoid compiling a second definition of `COAPI_OptionalWorkBudget` alongside Core.

* [Optional work budget](COAPI_OptionalWorkBudget.c) is the scheduling class extracted from the 2.5.26 cleanup component. Supply a monotonic millisecond clock and measured FPS to `Observe` about once per second. `Level` returns 0 through 5. Sustained pressure takes 15 seconds to raise the level. Recovery takes a minute. A measurement gap above five seconds returns the default level. The caller chooses which optional work to defer. Keep player input and simulation independent of this queue.
* [Team balance](COExample_Balance.c) isolates the count rules from the server component. Pass authoritative counts, current team (empty for a new join) and requested team to `AllowsCounts`. A switch changes the gap by two. A move toward the smaller team can help even while the gap remains above four. This example omits reconnect storage and role checks.
* [Workbench checks](COExample_Checks.c) demonstrate admission, pressure and stale samples. They are a new example. The original game routines ran in the 2.5.26 build. Run the extracted version locally before integrating it.

## Compare FPS without sharing player logs

With Python 3.11 or newer, run these commands from the repository root.

```sh
python -m coapi.framework.frame_compare examples/frame-blocks.json
python -m unittest discover -s tests -p test_frame_compare.py
```

The [sample](../../examples/frame-blocks.json) is synthetic. It shows six comparable blocks with a 1% rise in typical FPS and a 10% drop in the lower tail. That combination triggers review.

Use one row per complete, non-overlapping five-minute block. Keep map, hardware, server settings, sampling interval and provider set consistent. Exclude startup, restarts, partial intervals and telemetry gaps. Number blocks uniquely within each version. Use median counts, mission age in seconds and FPS percentiles for the same interval. Never include player information.

The [comparison tool](../../coapi/framework/frame_compare.py) pairs each current block, in block order, to its closest remaining baseline by summed normalized distance. Maximum differences are three players, ten AI, three active vehicles, fifteen total vehicles and 30 minutes of mission age. It reports unmatched blocks. Fewer than six pairs gives no estimate. A median paired loss of 5% in either measure triggers review. The result is descriptive. Sample selection and differences between battles can still influence it.

## Follow updates

Use GitHub Releases to follow game updates tagged `game-vX.Y.Z`. Framework releases use `vX.Y.Z`. Each game release links to a change log and a checksummed selection of reusable source. The Workshop remains the place to install the complete game addon. Provider assets, account data, private moderation tools and production configuration stay out of these packages.
