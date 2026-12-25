# v2 model and method choice (development classes only, before any held-out or fine score)

Mean top-20 precision over the 15 development classes, shapes A, B and C weighted equally, on the v2 dev trials built from the round-2 key (eval/v3_explore.py). Held-out and fine trials were not scored for any of these.

| model : method | strict mean | A | B | C |
|---|---|---|---|---|
| dinov2-l : prototype + diffusion | 0.906 | 0.864 | 0.911 | 0.943 |
| dinov2-l & dinov2-b ensemble : diffusion | 0.911 | 0.871 | 0.918 | 0.945 |
| dinov2-l & pe-core-l ensemble : diffusion | 0.908 | 0.865 | 0.915 | 0.944 |
| dinov2-l & siglip2-so400m ensemble : diffusion | 0.909 | 0.870 | 0.917 | 0.941 |
| dinov2-l : diffusion k30 top800 | 0.907 | 0.866 | 0.911 | 0.944 |
| dinov2-l : folder-centred + diffusion | 0.902 | 0.858 | 0.908 | 0.938 |
| dinov2-b : prototype + diffusion | 0.900 | 0.859 | 0.907 | 0.935 |
| dinov2-l-reg : prototype | 0.887 | 0.839 | 0.892 | 0.929 |
| dinov2-b regions (CLS 0.5 + region chamfer 0.5), no diffusion | 0.884 | 0.834 | 0.896 | 0.923 |
| dinov2-b CLS prototype, no diffusion | 0.877 | 0.826 | 0.889 | 0.916 |
| pe-core-l : diffusion | 0.823 | 0.775 | 0.839 | 0.855 |
| clip-b16 : diffusion | 0.814 | 0.787 | 0.821 | 0.835 |
| siglip2-so400m : diffusion | 0.813 | 0.772 | 0.826 | 0.841 |

A linear map trained with a contrastive loss on other classes (3-fold by class, eval/v3_learn.py) lowered unseen-class precision every time (dinov2-l 0.878 raw to 0.835-0.842 mapped; dinov2-b 0.877 to 0.845), so no trained head ships: it learns the training styles, not style in general.

Winner by the plan's rule (highest dev mean; within 0.01 the smaller model wins): **dinov2-b, prototype + diffusion** (0.900, 173 MB fp16) over dinov2-l (0.906, about 600 MB) and the two-model ensembles (0.908-0.911, two models in the browser). It is the model the page already ships, so C5, C6 and C8 carry over and are re-run.

Where the misses are (dinov2-l, dev, top 20): most wrong results are photos the readers labelled `unclear` or `other`, and 45-67% of the wrong results in the weaker classes are other photos of a target building (too far, cropped, or a plain side). Stalinist misses are mostly porticoes labelled `temple_front` by the precedence rule. So a lenient, building-level number (a photo of a building that has photos of the target class counts right, interiors and non-buildings never do) is reported beside the strict one: dev 0.951 for dinov2-l, 0.942 for dinov2-b. Strict still decides pass.
