# Model selection (development styles only)

Winner: **dinov2-s:proto** (fp16 ONNX about 44 MB). Rule: best mean strict top-20 precision over shapes A, B, C among models whose fp16 ONNX is at most 150 MB; within 0.01 the smaller model wins.

| model | method | fp16 MB | eligible | mean P@20 | A | B | C | worst style/shape |
|---|---|---|---|---|---|---|---|---|
| dinov2-b | proto | 172 | no (over limit) | 0.5609 | 0.492 | 0.557 | 0.633 | 0.200 |
| dinov2-b | protoknn | 172 | no (over limit) | 0.5546 | 0.492 | 0.547 | 0.625 | 0.180 |
| dinov2-s | proto | 44 | yes | 0.5124 | 0.444 | 0.511 | 0.582 | 0.175 |
| dinov2-b | max | 172 | no (over limit) | 0.5115 | 0.479 | 0.515 | 0.540 | 0.188 |
| dinov2-s | protoknn | 44 | yes | 0.5080 | 0.439 | 0.505 | 0.580 | 0.151 |
| dinov2-s | max | 44 | yes | 0.4626 | 0.420 | 0.465 | 0.503 | 0.139 |
| siglip2-b16 | proto | 186 | no (over limit) | 0.4156 | 0.367 | 0.413 | 0.466 | 0.114 |
| siglip2-b16 | protoknn | 186 | no (over limit) | 0.4146 | 0.365 | 0.413 | 0.466 | 0.105 |
| clip-b16 | protoknn | 172 | no (over limit) | 0.4046 | 0.355 | 0.402 | 0.457 | 0.117 |
| clip-b16 | proto | 172 | no (over limit) | 0.4036 | 0.357 | 0.406 | 0.447 | 0.133 |
| clip-b32 | proto | 176 | no (over limit) | 0.3954 | 0.343 | 0.400 | 0.442 | 0.113 |
| clip-b32 | protoknn | 176 | no (over limit) | 0.3940 | 0.340 | 0.395 | 0.447 | 0.110 |
| mobileclip2-s0 | protoknn | 60 | yes | 0.3878 | 0.336 | 0.382 | 0.446 | 0.109 |
| mobileclip2-s0 | proto | 60 | yes | 0.3817 | 0.332 | 0.375 | 0.438 | 0.107 |
| siglip2-b16 | max | 186 | no (over limit) | 0.3783 | 0.353 | 0.376 | 0.405 | 0.128 |
| clip-b16 | max | 172 | no (over limit) | 0.3731 | 0.347 | 0.373 | 0.399 | 0.112 |
| mobileclip2-s0 | max | 60 | yes | 0.3586 | 0.329 | 0.352 | 0.395 | 0.118 |
| clip-b32 | max | 176 | no (over limit) | 0.3564 | 0.333 | 0.352 | 0.385 | 0.114 |
