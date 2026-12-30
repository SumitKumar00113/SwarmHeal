# R6 results

## Measurement

The default zone waiting limit is 20 simulated seconds. Results below combine the seeded split/failure scenario (seeds 1729-1828) and the unpicked-job failure scenario (seeds 1829-1928). Each algorithm ran 200 simulations across those two scenarios, for 400 simulation runs total. The plain auction implementation is unchanged.

| Measure | SwarmHeal | Plain auction |
| --- | ---: | ---: |
| Wasted trips | 139 | 107 |
| Zone timeout | 0 | 0 |
| False failure detection during a split | 16 | 0 |
| Lost claims | 0 | 0 |
| Other | 123 | 107 |

Cause counts use the tightened attribution rule and are not comparable with the earlier 312/228 breakdown.

| Other wasted trips by scenario | SwarmHeal | Plain auction |
| --- | ---: | ---: |
| Seeded split/failure (1729-1828) | 109 | 93 |
| Unpicked-job failure (1829-1928) | 14 | 14 |

Both algorithms count a wasted trip using the same simulator rule: a trip is keyed by `(order_id, drone_id)` after that owner begins moving toward pickup; it is counted once if its claim is lost, changes owner, or its carrier fails before successful delivery. The shared `record_waste` path and `wasted_flights` set implement this rule. The “false failure detection during a split” cause is assigned only when an agent's failure detection during the split actually leads that agent to lose or release the claim, or change its owner. A detection by itself does not label a wasted trip.

Across these runs, SwarmHeal delivered 1,221 orders and stranded 79; the plain auction delivered 1,209 and stranded 91. Of 12 failed-drone jobs that were unpicked at failure, SwarmHeal reassigned all 12 (100%). With a 20-second wait, mean reassignment delay from failure was 24.5 seconds: the 4.5-second heartbeat detection delay plus the 20-second wait.

## R6 target and trade-off

The R6 target is 50% fewer wasted trips than the plain auction. That target allows at most 53 wasted trips for this baseline's 107. SwarmHeal recorded 139, which is 32 more trips than the auction and 86 over the target ceiling. R6's wasted-trip target was missed.

The 20-second wait reassigned every eligible failed-drone job in these runs, with a corresponding delay before reassignment when the reachable group did not cover the job's home zone. This leaves more time for the home-zone group to retain work, while delaying work transfer when that group remains unreachable.
