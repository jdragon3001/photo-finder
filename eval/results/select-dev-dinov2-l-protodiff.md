# dev results: dinov2-l / protodiff

**Styles under 0.90 top-20 precision (strict) in at least one shape: 15 of 16**: Art Deco, Baroque, Beaux-Arts, Brutalist, Byzantine, Colonial Revival, Federal, Gothic Revival, Modern, Ottoman, Postmodern, Queen Anne (US), Renaissance Revival, Romanesque Revival, Tudor Revival

Too thin to score (listed, not scored): Pahlavi (8 pool buildings, 38 pool photos, 3 example buildings (need 15, 60, 4)); Qajar (12 pool buildings, 55 pool photos, 5 example buildings (need 15, 60, 4))

| style | shape | strict P@20 | 95% interval | lenient P@20 | 95% interval | AP | trials |
|---|---|---|---|---|---|---|---|
| Art Deco | A | 0.482 **below bar** | 0.412-0.550 | 0.482 | 0.412-0.550 | 0.293 | 50 |
| Art Deco | B | 0.660 **below bar** | 0.588-0.727 | 0.660 | 0.588-0.727 | 0.403 | 50 |
| Art Deco | C | 0.749 **below bar** | 0.695-0.798 | 0.749 | 0.695-0.798 | 0.472 | 50 |
| Baroque | A | 0.524 **below bar** | 0.459-0.597 | 0.524 | 0.459-0.597 | 0.287 | 50 |
| Baroque | B | 0.599 **below bar** | 0.521-0.682 | 0.599 | 0.521-0.682 | 0.360 | 50 |
| Baroque | C | 0.670 **below bar** | 0.601-0.739 | 0.670 | 0.601-0.739 | 0.446 | 50 |
| Beaux-Arts | A | 0.607 **below bar** | 0.513-0.698 | 0.607 | 0.513-0.698 | 0.309 | 50 |
| Beaux-Arts | B | 0.627 **below bar** | 0.546-0.708 | 0.627 | 0.546-0.708 | 0.357 | 50 |
| Beaux-Arts | C | 0.719 **below bar** | 0.673-0.766 | 0.719 | 0.673-0.766 | 0.336 | 50 |
| Brutalist | A | 0.610 **below bar** | 0.564-0.652 | 0.801 | 0.748-0.852 | 0.461 | 50 |
| Brutalist | B | 0.676 **below bar** | 0.638-0.714 | 0.821 | 0.784-0.858 | 0.531 | 50 |
| Brutalist | C | 0.674 **below bar** | 0.644-0.705 | 0.871 | 0.840-0.900 | 0.555 | 50 |
| Byzantine | A | 0.881 **below bar** | 0.841-0.919 | 0.881 | 0.841-0.919 | 0.611 | 50 |
| Byzantine | B | 0.959 | 0.937-0.977 | 0.959 | 0.937-0.977 | 0.671 | 50 |
| Byzantine | C | 0.971 | 0.957-0.984 | 0.971 | 0.957-0.984 | 0.731 | 50 |
| Colonial Revival | A | 0.241 **below bar** | 0.165-0.320 | 0.419 | 0.344-0.498 | 0.161 | 50 |
| Colonial Revival | B | 0.332 **below bar** | 0.255-0.407 | 0.487 | 0.420-0.556 | 0.200 | 50 |
| Colonial Revival | C | 0.468 **below bar** | 0.386-0.549 | 0.603 | 0.542-0.666 | 0.251 | 50 |
| Federal | A | 0.416 **below bar** | 0.341-0.487 | 0.447 | 0.369-0.525 | 0.282 | 50 |
| Federal | B | 0.630 **below bar** | 0.581-0.679 | 0.670 | 0.615-0.724 | 0.382 | 50 |
| Federal | C | 0.637 **below bar** | 0.581-0.691 | 0.677 | 0.618-0.736 | 0.408 | 50 |
| Gothic Revival | A | 0.246 **below bar** | 0.162-0.338 | 0.246 | 0.162-0.338 | 0.162 | 50 |
| Gothic Revival | B | 0.352 **below bar** | 0.265-0.440 | 0.352 | 0.265-0.440 | 0.192 | 50 |
| Gothic Revival | C | 0.536 **below bar** | 0.446-0.622 | 0.536 | 0.446-0.622 | 0.264 | 50 |
| Modern | A | 0.226 **below bar** | 0.151-0.303 | 0.462 | 0.365-0.560 | 0.165 | 50 |
| Modern | B | 0.292 **below bar** | 0.213-0.376 | 0.565 | 0.474-0.660 | 0.197 | 50 |
| Modern | C | 0.321 **below bar** | 0.250-0.395 | 0.717 | 0.638-0.790 | 0.247 | 50 |
| Ottoman | A | 0.485 **below bar** | 0.382-0.591 | 0.485 | 0.382-0.591 | 0.439 | 50 |
| Ottoman | B | 0.560 **below bar** | 0.474-0.657 | 0.560 | 0.474-0.657 | 0.506 | 50 |
| Ottoman | C | 0.775 **below bar** | 0.706-0.840 | 0.775 | 0.706-0.840 | 0.649 | 50 |
| Postmodern | A | 0.449 **below bar** | 0.367-0.526 | 0.449 | 0.367-0.526 | 0.269 | 50 |
| Postmodern | B | 0.383 **below bar** | 0.302-0.459 | 0.383 | 0.302-0.459 | 0.258 | 50 |
| Postmodern | C | 0.607 **below bar** | 0.537-0.669 | 0.607 | 0.537-0.669 | 0.359 | 50 |
| Queen Anne (US) | A | 0.723 **below bar** | 0.644-0.795 | 0.723 | 0.644-0.795 | 0.492 | 50 |
| Queen Anne (US) | B | 0.845 **below bar** | 0.810-0.879 | 0.845 | 0.810-0.879 | 0.576 | 50 |
| Queen Anne (US) | C | 0.887 **below bar** | 0.852-0.919 | 0.887 | 0.852-0.919 | 0.611 | 50 |
| Renaissance Revival | A | 0.261 **below bar** | 0.213-0.311 | 0.373 | 0.302-0.448 | 0.115 | 50 |
| Renaissance Revival | B | 0.375 **below bar** | 0.316-0.431 | 0.496 | 0.422-0.568 | 0.161 | 50 |
| Renaissance Revival | C | 0.523 **below bar** | 0.468-0.576 | 0.672 | 0.615-0.730 | 0.225 | 50 |
| Romanesque Revival | A | 0.591 **below bar** | 0.519-0.661 | 0.645 | 0.577-0.709 | 0.327 | 50 |
| Romanesque Revival | B | 0.676 **below bar** | 0.615-0.732 | 0.722 | 0.666-0.775 | 0.398 | 50 |
| Romanesque Revival | C | 0.783 **below bar** | 0.736-0.827 | 0.816 | 0.777-0.857 | 0.497 | 50 |
| Russian Revival | A | 0.936 | 0.882-0.979 | 0.936 | 0.882-0.979 | 0.809 | 50 |
| Russian Revival | B | 0.997 | 0.991-1.000 | 0.997 | 0.991-1.000 | 0.885 | 50 |
| Russian Revival | C | 0.998 | 0.995-1.000 | 0.998 | 0.995-1.000 | 0.899 | 50 |
| Tudor Revival | A | 0.622 **below bar** | 0.543-0.705 | 0.622 | 0.543-0.705 | 0.395 | 50 |
| Tudor Revival | B | 0.738 **below bar** | 0.671-0.802 | 0.738 | 0.671-0.802 | 0.481 | 50 |
| Tudor Revival | C | 0.837 **below bar** | 0.785-0.881 | 0.837 | 0.785-0.881 | 0.544 | 50 |
