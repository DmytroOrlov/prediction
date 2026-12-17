# Predictions v0.4.4.1 — geographic scaffold / базовый географический каркас

## Scope and limits
Reference layer appended to v0.4.3.3.b.4. All original files other than active manifest preserved. The previous manifest is stored under manifest_v0433b4_preserved.json. 249 ISO 3166-1 countries/areas (not 249 sovereign states), 29 M49 statistical regions/subregions + World. ISO/CLDR local package data; regional assignments manually transcribed against M49 reference. Taiwan is a separate ISO context; no separate M49 regional assignment or sovereignty claim. Current reference snapshot 2026-12-12. EU (27) and euro area (21) members stored as snapshot only; other group definitions not yet bound. No boundary geometry, current routes, trade flow, capacity, production, reserves, or historical membership inferred.

`DIRECT_REFERENCE` is an exact/curated scope reference, not verification of the observation or a physical event location. `CONTEXT_ANCHOR` preserves an actor jurisdiction or a qualified geographical scope. `MULTI_ANCHOR` stores multiple mentions without direction. Unresolved/non-geographic labels, generic assets, scenario scopes and missing values stay separate; empty is not World. Some named port areas and waterways are interpreted from catalog context, not precise terminals or sites. Named pipelines are system candidates only. Corridor endpoints are unordered coarse scopes, not physical paths, edges or confirmed traffic. `edge_geo_context` compares anchor sets only; DISTINCT_ANCHORS is not cross-border causation. No automatic propagation, approved physical exposure or new economic graph edges. All previous backlogs preserved, four geographic tasks carried forward.

## Run (standard library Python)
Extract archive, then:
```
python geo_lookup_v0441.py scope "ФРС"
python geo_lookup_v0441.py events "США" --direct-only --limit 5
python geo_lookup_v0441.py events "США" --children --limit 5
python geo_lookup_v0441.py events "Еврозона" --members --as-of 2026-12-12 --limit 5
python geo_lookup_v0441.py related "Суэцкий канал"
python test_geo_lookup_v0441.py
```
`resolve` matches exact reference ID/normalized aliases, `scope` exact raw label, `event` original Event_ID, `related` reference relationships. `events` lists candidate scope matches; optional children/members expansion; members require the exact snapshot date. Not for historical simulation yet. No writes or routing.

## Next: 4.4.2
Build the minimal productive and logistics network: concrete facilities/sites, commodity identities, directional physical route links and aggregate trade/production data where available. Prioritize a small demonstrable end-to-end commodity chain. Do not start another audit-only stage; resolve noncritical gaps when needed in prototype. Use geo_extension_contract and geography_backlog as interface and queue.
