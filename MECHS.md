# Backfocus mechanical interface audit

The 12,111 catalog definitions have 24,222 ends. Of those, 21,219 have a label,
2,106 of the labeled ends lack gender, and 3,003 ends lack a label.
Counting each catalog end once yields 29 labels. Observations use the raw
Backfocus labels and genders. Components store normalized connection arrays.
Saved copies and stock quantities do not increase the counts.

## Review priorities

- M81 occurs once on the Baader M81→M68 Adapter. Check that part before assigning a pitch. Only the male side appears. QHY 4-bolt appears only as female.
- The Unistellar eVscope 2 has a camera-side gender without an interface label.
- Check the Celestron T-Adapter in the owned inventory. Its catalog entry says 2-inch while two saved configurations say SCT. A 50.8 mm slip fit and a 2-inch threaded coupling are distinct.
- The slip-fit convention is inferred. The importer retains male eyepiece barrels and reverses other Backfocus barrel genders. Review custom adapters before relying on this assumption.
- A dash means no default in this reference set. Bolt patterns require separate identification. Defaults are working assumptions. Backfocus supplies no pitch frequencies. Explicit component pitches override defaults.

## Catalog ends and default sizes

Label | Ends | Missing gender | Default standard
--- | ---: | ---: | ---
M42 | 4765 | 570 | M42×0.75
M48 | 4510 | 566 | M48×0.75
M54 | 3361 | 422 | M54×0.75
M68 | 1949 | 212 | M68×1
1.25" | 1584 | 0 | 31.75 mm barrel
2" | 830 | 0 | 50.8 mm barrel
SC (Schmidt-Cassegrain) | 754 | 48 | 2"-24 SCT
M72 | 714 | 94 | M72×1
M82 | 562 | 54 | M82×1
M92 | 549 | 66 | M92×1
M117 | 225 | 20 | M117×1
CS | 205 | 0 | 1"-32
M84 | 189 | 16 | M84×1
Sony E | 175 | 0 | Sony E (46.1 mm)
EOS | 174 | 0 | Canon EF (54 mm)
M56 | 163 | 24 | M56×0.75
Nikon F | 119 | 0 | Nikon F (47 mm)
Canon RF | 75 | 0 | Canon RF (54 mm)
M63 | 75 | 14 | M63×1
Nikon Z | 62 | 0 | Nikon Z (55 mm)
Fuji X | 58 | 0 | Fujifilm X (43.5 mm)
MFT | 40 | 0 | Micro Four Thirds (38 mm)
ZWO 6-bolt | 29 | 0 | —
ZWO 4-bolt | 20 | 0 | —
QHY 4-bolt | 18 | 0 | —
Pentax K | 8 | 0 | Pentax K (48 mm)
M52 | 3 | 0 | M52×0.75
M28.5 | 2 | 0 | M28.5×0.6
M81 | 1 | 0 | —

## References

[Agena’s astronomy thread guide](https://agenaastro.com/articles/guides/astronomy-threads-explained.html)
covers common filter, T, CS, SCT and focuser threads. Barrel dimensions use
25.4 mm per inch. [Baader’s M54 discussion](https://www.baader-planetarium.com/en/blog/eyepiece-projection-with-large-eyepieces-and-the-m54-system/)
confirms the pitch ambiguity. Additional examples come from
[APM’s M82 adapter](https://www.apm-telescopes.net/en/apm-riccardi-apo-reducer-adapter-from-starlight-35-focuser-to-m82x1-id-thread)
and the [Takahashi M52 adapter listing](https://astronomyplus.com/products/takahashi-adaptor-m56-to-m52-tkp20001).

## Bayonet dimensions

The diameter column uses nominal inner diameter in millimetres. The clear throat
between the bayonet lugs can be smaller. Pitch is NULL. Match on mount identity
and gender, since EF and RF share a diameter. The legacy EOS label generally
denotes EF, but Backfocus also uses it for the RF-mount EOS Ra.

Sources include [Canon](https://www.usa.canon.com/pro/rf-lens-world/advantages),
[the camera mount comparison](https://www.craftfilmschool.com/crsartinfo/camera-lens-mounts-explained-for-all-camera)
and [LightPoint](https://www.lightpoint.info/en/photo/lens-mounts/1628-lens-mount-micro-four-thirds).
