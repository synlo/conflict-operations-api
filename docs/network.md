# Compare two hosting locations

Use paired samples to check who would benefit from a server move and who could lose out. The comparison runs offline. It contacts no hosts and changes no settings.

## Run an example

This example models a week in which a new location improves typical round trips by 16 ms but slows down one city. The report flags the local regression.

```python
from coapi.framework.network import REGIONS, PERIOD, WEEK, compare

pairs = [
    (slot, city, 100, 107 if city == "Sydney" else 84)
    for slot in range(0, WEEK, PERIOD)
    for cities in REGIONS.values()
    for city in cities
]
result = compare(pairs, end=WEEK)
print(result["shortlist"], result["reasons"])
```

## Use real samples

Feed one row per city and 15-minute interval. Each row contains the interval start in Unix seconds, city from `REGIONS`, reference round trip in milliseconds and candidate round trip in milliseconds. Use the same probes for both hosts within that interval. Pass the exclusive end of the last complete interval as `end`. Omit missing readings and keep player details out of the data.

Each region needs at least four cities in 72 intervals per day for seven days. Each city needs 336 qualifying pairs. The median and 95th percentile must stay within 5 ms of the original for Australia and Europe, including individual cities. The North American median can increase by at most 10 ms. Australia or Europe must improve its median by at least 15 ms or reduce the gap between its median and 95th percentile by at least 20%.

A shortlist is a reason to test in game. Check real sessions at busy times, recovery options and costs before moving. A ping cannot establish gameplay latency, packet loss during play or console performance.
