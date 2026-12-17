# Predictions — v0.4.3.3.b.4: closing operationalization audit

Scope deliberately bounded: preserve source data, check catalog/overlay joins, rerun six isolated suites, test a read-only routing gate and a small explicit synthetic arithmetic/forecast handoff. No new economic claims or historical data, no additional family-by-family reanalysis.

## Decision
Ready to start 4.4 geography; NOT ready for production propagation. All 15,437 edges are still HYPOTHESIS_ONLY and blocked by the review route. 195 mirrored families have drafts, 945 pairs / 1,890 unique edges have detailed overlays. Remaining edges are registry-only, not operationalized by this block. F136 is routed to FORECAST instead of CAUSAL; both historical overlays remain, never apply both. The 68 explicit follow-ups are handed to geography, later model design or data binding/validation, not prerequisites for starting geography. All families still need context binding and validation.

## Minimal integration contract
1. A production block takes precedence over any proposal, old sign, synthetic test result or route. No automatic world or graph writes.
2. One primary review route per edge/family; `REGISTRY_ONLY` and `DEFER_*` are not execution paths. The review gate does not dispatch models or enforce their behavior if called directly.
3. For future connections, require explicit common scope/entity/metric IDs, definition version, unit, period/horizon, data vintage, availability/first-seen timestamps, declared episode and scenario IDs. Do not equate matching raw labels, or a numerical output with a real observation. Do not transfer descriptive contrasts as identified causal coefficients. Observed WORLD and BELIEF/FORECAST stay separate.
4. Only one evaluated calculation per output identity and matching context/period/vintage/scenario; mirror directions aren't extra independent evidence; common episodes counted by explicitly reviewed identity; bounds constrain feasible states, not shock strength. Existing dedup groups remain design-only. Full persistent dedup, binding and integration are not implemented.
5. The smoke tests explicitly map synthetic joint atoms and a calculator output into a forecast mixture; this checks mathematics and policy, not economic interoperability of real contexts. Metric, causal and direction modules still require adapters and bindings. No new graph edges, merges, probabilities or coefficients.

## Run (standard library Python)
From a scratch extraction of the zip, `python replay_calculator_v0433b4.py`, `python test_audit_v0433b4.py`. The five original test runners are listed in regression_v0433b4.csv (some regenerate their own result CSVs; use a scratch copy). Regression checks replay the original synthetic assumptions and expected values, not independent historical experiments.

## Handoff to 4.4
`geography_seed_v0433b4.csv` is a frequency inventory of raw scope labels, NOT a map of places. First classify country, administrative region, city, physical asset/site, maritime/land route, market/organization, sector/product, scenario and other non-geographic context; preserve raw text, explicitly mark missing and ambiguous labels. Then assign stable geographic/entity IDs and time-valid relationships. Prioritize country/region and physical routes, then asset/site and network links. Do not create fictitious locations or force non-geographic labels into geography. Prioritize four backlog tasks whose primary dependencies are geographic/network bindings (F019, F027, F113, F151), without claiming those bindings suffice to resolve them. Remaining tasks are not lost. No further audit-only stage required before starting 4.4.
