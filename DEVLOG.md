# Policy update

The baseline's existing three-sample throughput rule is unchanged for comparison.
The adaptive policy now uses a five-sample conservative throughput estimate,
segment fetch-time prediction with a 15% safety margin, buffer reserve checks,
quality-weighted switch cost, and hysteresis. It immediately falls back when the
buffer is at or below four seconds, and only recovers one quality rung after a
six-second buffer, three stable observations, and a two-segment cooldown.

`test_policy.py` covers stable bandwidth, a sudden drop, fluctuating bandwidth,
low buffer, recovery, and repeated switching. The playback simulation now drains
the buffer once per elapsed download interval, so the policy's buffer input
matches playback time.


## Earlier project notes (preserved)

# Vihaan's notes

**16 Oct** — Made small segment tables so I don't have to send video files around.

**20 Oct** — News looked fine at the middle levels in the proxy table. Football still had room to improve.

**26 Oct** — Tried one fixed level for mobile. It looked all right until the first dip.

**2 Nov** — My hand calculation has fewer stalls than the slow replay. I don't know which download is eating the extra buffer.

**5 Nov** — A segment starting right when the bandwidth changes seems to get the old rate.

**9 Nov** — Startup is reporting the first download time even though I asked the player to wait for two segments.

**14 Nov** — The two columns still match. I wanted to see if the next segment's complexity could change the decision.

**18 Nov** - Put the network and playback tracks on the same clock. The football dip is easier to find now. Both policies still pick the same levels.
