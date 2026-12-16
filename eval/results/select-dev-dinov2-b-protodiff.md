# dev results: dinov2-b / protodiff

**Styles under 0.90 top-20 precision (strict) in at least one shape: 15 of 16**: Art Deco, Baroque, Beaux-Arts, Brutalist, Byzantine, Colonial Revival, Federal, Gothic Revival, Modern, Ottoman, Postmodern, Queen Anne (US), Renaissance Revival, Romanesque Revival, Tudor Revival

Too thin to score (listed, not scored): Pahlavi (8 pool buildings, 38 pool photos, 3 example buildings (need 15, 60, 4)); Qajar (12 pool buildings, 55 pool photos, 5 example buildings (need 15, 60, 4))

| style | shape | strict P@20 | 95% interval | lenient P@20 | 95% interval | AP | trials |
|---|---|---|---|---|---|---|---|
| Art Deco | A | 0.514 **below bar** | 0.414-0.613 | 0.514 | 0.414-0.613 | 0.287 | 50 |
| Art Deco | B | 0.698 **below bar** | 0.625-0.763 | 0.698 | 0.625-0.763 | 0.404 | 50 |
| Art Deco | C | 0.782 **below bar** | 0.742-0.819 | 0.782 | 0.742-0.819 | 0.459 | 50 |
| Baroque | A | 0.572 **below bar** | 0.515-0.631 | 0.572 | 0.515-0.631 | 0.293 | 50 |
| Baroque | B | 0.614 **below bar** | 0.543-0.687 | 0.614 | 0.543-0.687 | 0.352 | 50 |
| Baroque | C | 0.681 **below bar** | 0.626-0.738 | 0.681 | 0.626-0.738 | 0.439 | 50 |
| Beaux-Arts | A | 0.486 **below bar** | 0.400-0.578 | 0.486 | 0.400-0.578 | 0.285 | 50 |
| Beaux-Arts | B | 0.549 **below bar** | 0.462-0.640 | 0.549 | 0.462-0.640 | 0.318 | 50 |
| Beaux-Arts | C | 0.602 **below bar** | 0.549-0.662 | 0.602 | 0.549-0.662 | 0.294 | 50 |
| Brutalist | A | 0.673 **below bar** | 0.634-0.709 | 0.799 | 0.747-0.847 | 0.496 | 50 |
| Brutalist | B | 0.706 **below bar** | 0.667-0.743 | 0.833 | 0.791-0.872 | 0.556 | 50 |
| Brutalist | C | 0.723 **below bar** | 0.684-0.760 | 0.883 | 0.847-0.915 | 0.591 | 50 |
| Byzantine | A | 0.788 **below bar** | 0.753-0.823 | 0.788 | 0.753-0.823 | 0.563 | 50 |
| Byzantine | B | 0.879 **below bar** | 0.856-0.903 | 0.879 | 0.856-0.903 | 0.628 | 50 |
| Byzantine | C | 0.911 | 0.886-0.936 | 0.911 | 0.886-0.936 | 0.667 | 50 |
| Colonial Revival | A | 0.211 **below bar** | 0.147-0.276 | 0.389 | 0.321-0.461 | 0.159 | 50 |
| Colonial Revival | B | 0.277 **below bar** | 0.223-0.330 | 0.461 | 0.401-0.522 | 0.194 | 50 |
| Colonial Revival | C | 0.452 **below bar** | 0.394-0.515 | 0.596 | 0.541-0.654 | 0.259 | 50 |
| Federal | A | 0.407 **below bar** | 0.333-0.483 | 0.440 | 0.367-0.515 | 0.243 | 50 |
| Federal | B | 0.598 **below bar** | 0.550-0.644 | 0.636 | 0.590-0.680 | 0.332 | 50 |
| Federal | C | 0.639 **below bar** | 0.589-0.683 | 0.664 | 0.614-0.709 | 0.357 | 50 |
| Gothic Revival | A | 0.232 **below bar** | 0.156-0.309 | 0.232 | 0.156-0.309 | 0.185 | 50 |
| Gothic Revival | B | 0.340 **below bar** | 0.259-0.417 | 0.340 | 0.259-0.417 | 0.213 | 50 |
| Gothic Revival | C | 0.530 **below bar** | 0.442-0.613 | 0.530 | 0.442-0.613 | 0.277 | 50 |
| Modern | A | 0.205 **below bar** | 0.133-0.285 | 0.433 | 0.329-0.540 | 0.143 | 50 |
| Modern | B | 0.211 **below bar** | 0.152-0.268 | 0.465 | 0.378-0.556 | 0.161 | 50 |
| Modern | C | 0.262 **below bar** | 0.216-0.311 | 0.619 | 0.553-0.680 | 0.200 | 50 |
| Ottoman | A | 0.476 **below bar** | 0.369-0.586 | 0.476 | 0.369-0.586 | 0.385 | 50 |
| Ottoman | B | 0.521 **below bar** | 0.433-0.618 | 0.521 | 0.433-0.618 | 0.439 | 50 |
| Ottoman | C | 0.646 **below bar** | 0.568-0.717 | 0.646 | 0.568-0.717 | 0.539 | 50 |
| Postmodern | A | 0.459 **below bar** | 0.373-0.540 | 0.459 | 0.373-0.540 | 0.282 | 50 |
| Postmodern | B | 0.436 **below bar** | 0.359-0.505 | 0.436 | 0.359-0.505 | 0.291 | 50 |
| Postmodern | C | 0.638 **below bar** | 0.582-0.690 | 0.638 | 0.582-0.690 | 0.395 | 50 |
| Queen Anne (US) | A | 0.776 **below bar** | 0.701-0.845 | 0.776 | 0.701-0.845 | 0.505 | 50 |
| Queen Anne (US) | B | 0.916 | 0.886-0.941 | 0.916 | 0.886-0.941 | 0.593 | 50 |
| Queen Anne (US) | C | 0.962 | 0.947-0.975 | 0.962 | 0.947-0.975 | 0.625 | 50 |
| Renaissance Revival | A | 0.311 **below bar** | 0.252-0.366 | 0.407 | 0.336-0.475 | 0.125 | 50 |
| Renaissance Revival | B | 0.366 **below bar** | 0.303-0.422 | 0.518 | 0.449-0.586 | 0.162 | 50 |
| Renaissance Revival | C | 0.483 **below bar** | 0.430-0.536 | 0.687 | 0.635-0.737 | 0.213 | 50 |
| Romanesque Revival | A | 0.582 **below bar** | 0.515-0.643 | 0.644 | 0.575-0.705 | 0.322 | 50 |
| Romanesque Revival | B | 0.686 **below bar** | 0.633-0.739 | 0.736 | 0.684-0.788 | 0.406 | 50 |
| Romanesque Revival | C | 0.794 **below bar** | 0.753-0.838 | 0.842 | 0.808-0.879 | 0.493 | 50 |
| Russian Revival | A | 0.963 | 0.937-0.985 | 0.963 | 0.937-0.985 | 0.812 | 50 |
| Russian Revival | B | 0.993 | 0.984-0.999 | 0.993 | 0.984-0.999 | 0.873 | 50 |
| Russian Revival | C | 1.000 | 1.000-1.000 | 1.000 | 1.000-1.000 | 0.891 | 50 |
| Tudor Revival | A | 0.633 **below bar** | 0.549-0.725 | 0.633 | 0.549-0.725 | 0.337 | 50 |
| Tudor Revival | B | 0.685 **below bar** | 0.624-0.748 | 0.685 | 0.624-0.748 | 0.398 | 50 |
| Tudor Revival | C | 0.770 **below bar** | 0.724-0.813 | 0.770 | 0.724-0.813 | 0.437 | 50 |
