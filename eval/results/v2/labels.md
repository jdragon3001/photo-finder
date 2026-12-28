# v2 answer key: label audit

Every photo's label is what blind readers saw in the photo, under data/v2/taxonomy.md. Readers never saw a candidate style, a file name or a model score. A class label stays only when Opus readers A and B both name it with high confidence, or when they agree and a third Opus reader (brief C) names it with high confidence; contested photos are left out of every pool.

## Why Opus, not Haiku or Sonnet

Gold test (300 photos labelled by the main agent): Haiku briefs agreed 0.757 / 0.750, then 0.763 / 0.780 after revision, under the 0.90 gate, so Haiku reads no classes. Haiku runs only the first pass (drop clear non-buildings), where it wrongly dropped 0 of 100 class-labelled gold photos. Opus passed the gate and reads every class.

## Audit 1 (2026-12-16, first key)

300 random photos, main agent blind: 8.0% wrong (Wilson upper 11.6%), failed. Every class label held with high confidence by both readers was right (33/33), so the strict rule above replaced the first key.

## Audit 2 (2026-12-25, strict key after rounds 1-2)

400 photos never seen in audit 1, seeded sample (300 class labels, 100 non-class labels), read blind by four Opus auditors under an architectural-historian brief (briefs/auditor.md), each giving the label and the visible features that decided it.

- Disagree on class-or-none: 5 of 400 = 1.3%, Wilson 95% [0.5%, 2.9%]. Bar (upper end 5% or less): PASS.
- Precision of the key's class labels: 296 of 300 (98.7%).
- Exact-label agreement: 380 of 400.
- The main agent looked at the four class-label disputes: u-00380 (Temple of Apollo, Rhodes: Doric capitals are visible; key right), u-00291 (cropped Beaux-Arts corner with cartouches and rustication; key right), u-00326 (pared-down brick church, round arches; auditor right, should be unclear), u-00349 (Victorian brick house, turret hidden; auditor right, should be unclear). So about 2 wrong class labels in 300 (0.7%).
- 4 of the 5 disputes came from the third-reader path (readers A+B+C), which holds a minority of class labels.

Caveat: readers and auditors are all Claude models, so an error they all share would not show here. The MonuMAI check (expert labels from another source) and the main agent's own looks are the outside checks.
