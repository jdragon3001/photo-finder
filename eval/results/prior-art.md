# Prior art: architectural style classification and retrieval

Read before building (step 0). Numbers marked (checked) were read in the source in this run; the rest come from the repo's own research report (`docs/research/architecture-finder.md`) and are marked (report).

| Work | What it did | Data | Numbers | What failed or limits | What this build takes |
|---|---|---|---|---|---|
| Xu et al., ECCV 2014, "Architectural Style Classification using Multinomial Latent Logistic Regression" (checked, PDF) | Deformable part models plus a latent logistic regression, combined with spatial pyramid features | 25 styles crawled from Wikimedia Commons' "Architecture by style" tree, then hand-filtered to exterior facades only | 10-class subset, 30 training images per class, 1,716 test images: about 70% accuracy for the combined method | The paper itself says styles overlap (revival, rebellion, regional), so a strict single label is "difficult"; closed set of 25 styles | Commons as a label source, exterior-only filtering (done here with Wikidata building ground truth plus a Haiku check), and the warning that near styles (revivals) are the hard cases, which is why strict and lenient scores are reported side by side |
| dumitrux/architectural-style-recognition (checked, README) | fastai classifier on the Xu data plus Google Images scrapes | 10,113 images, 25 styles | "nearly 70%" accuracy, copied from the paper | Closed set, photo-level split (no building grouping stated), so scores can leak | Grouped-by-building splits; open-set ranking instead of a closed classifier |
| Barz and Denzler, NeurIPS Datasets 2021, WikiChurches (checked, arXiv) | Fine-grained, hierarchical church style benchmark; ResNet-50 and TResNet-M baselines | 9,485 church images with labels from Wikipedia/Wikidata, 631 bounding boxes for 139 churches | ResNet-50 ImageNet-1k, 60.2% balanced accuracy at low resolution; TResNet-M ImageNet-21k 69.5% on six classes | Imbalanced classes, many viewpoints, hierarchical labels only partly precise | Same idea of taking style labels from Wikidata per building; building-level labels, and the hierarchy idea for the lenient score (P279 parent/child) |
| ARCHICLIP, CAADRIA 2024 (checked, PDF) | CLIP fine-tuned on architecture project descriptions and tags | project-description and tag data, 60/40 train/validation split | classification gains reported relative to stock CLIP | Needs tags and fine-tuning; text tower required, which this page does not ship | Confirms a stock image encoder is the baseline to beat; fine-tuning is out of scope here, a light linear probe on frozen embeddings is the step-10 fallback |
| ArchDiffBench, 2025 (report) | Expert-rated and text-analysed benchmark of style differences | expert evaluations plus text | no retrieval number found | Generation-oriented, not a retrieval test | Not reused |
| Immich smart search (report) | CLIP text or image embedding, nearest-neighbour search over a private library | user photos | no similarity cutoff in the query | Typed text, no per-style evaluation | Ranked list with "load more" and no raw cosine slider |
| Yale DH Lab PixPlot (report) | ImageNet Inception features projected with UMAP into a 2-D map | Yale slide collection sample | none (exploration tool) | Shows visual clusters, answers no question | Positioning: this page answers "find more like these" for a private folder |
| ILIAS, Revisited Oxford/Paris, DINOv3 paper (report) | Instance retrieval benchmarks: DINO models strong on same-building retrieval; light linear adaptation and local re-ranking help | public benchmark sets | Oxford-Hard/Paris-Hard mAP: DINOv2 58.2/84.6 vs SigLIP 2 25.1/60.9 (secondhand table) | Same-building, not same-style | Query and database kept apart, grouped splits, mAP and precision at k over many seeded queries |
| Nara et al. 2024, CLIP relevance feedback (report) | One round of yes/no feedback then 1-NN | COCO, Fashion200k, MIT-States, CUB, Cars | up to +9.5 Recall@1 points | Generic images | The yes/no feedback design (yes adds to the query, no fits a regularised logistic regression) |

## What this build takes, in short

1. Labels at the building level from Wikidata (P149) with Commons categories as the photo source, as Xu and WikiChurches did, but with every split grouped by building.
2. Exterior-only, photograph-only filtering with two checks, because the Commons trees contain interiors, drawings, manuscripts and close-up details (seen in a first sheet of 16 tiles in this run: 8 of 16 would have been wrong).
3. Open-set ranking judged by precision at 20 and mAP, not a closed 25-class accuracy, and no fixed cosine cutoff.
4. Strict style labels reported beside a lenient score for parent and child styles, since earlier work found the confusion is concentrated between adjacent styles.

## Not verified

Whether ARCHICLIP's headline numbers transfer, any published retrieval number for architectural style, the DINOv3 gating terms (the DINOv3 checkpoint was gated on Hugging Face in this run and could not be downloaded, so it is not scored).
