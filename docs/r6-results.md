# R6 results

## Measurement

The default zone waiting limit is 20 simulated seconds. Results below combine the seeded split/failure scenario and the unpicked-job failure scenario, each run with seeds 1729-1828 and 1829-1928 inclusive. This is 400 runs per algorithm across the two scenarios. The plain auction implementation is unchanged.

| Measure | SwarmHeal | Plain auction |
| --- | ---: | ---: |
| Wasted trips | 312 | 228 |
| Zone timeout | 0 | 0 |
| False failure detection during a split | 248 | 164 |
| Lost claims | 0 | 0 |
| Other | 64 | 64 |

Both algorithms count a wasted trip using the same simulator rule: a trip is keyed by `(order_id, drone_id)` after that owner begins moving toward pickup; it is counted once if its claim is lost, changes owner, or its carrier fails before successful delivery. The shared `record_waste` path and `wasted_flights` set implement this rule. Cause labels are assigned after the same predicate identifies the wasted trip.

Across these runs, SwarmHeal delivered 2,447 orders and stranded 153; the plain auction delivered 2,413 and stranded 187. Of 37 failed-drone jobs that were unpicked at failure, SwarmHeal reassigned all 37 (100%). With a 20-second wait, mean reassignment delay from failure was 24.5 seconds: the 4.5-second heartbeat detection delay plus the 20-second wait.

## R6 target and trade-off

The R6 target is 50% fewer wasted trips than the plain auction. That target would allow at most 114 wasted trips for this baseline's 228. SwarmHeal recorded 312, which is 84 more trips than the auction and 198 over the target ceiling. R6's wasted-trip target was missed.

The 20-second wait reassigned every eligible failed-drone job in these runs, with a corresponding delay before reassignment when the reachable group did not cover the job's home zone. This leaves more time for the home-zone group to retain work, while delaying work transfer when that group remains unreachable.
