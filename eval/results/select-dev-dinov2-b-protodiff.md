# dev results: dinov2-b / protodiff

**Styles under 0.90 top-20 precision (strict) in at least one shape: 15 of 16**: Art Deco, Baroque, Beaux-Arts, Brutalist, Byzantine, Colonial Revival, Federal, Gothic Revival, Modern, Ottoman, Postmodern, Queen Anne (US), Renaissance Revival, Romanesque Revival, Tudor Revival

Too thin to score (listed, not scored): Pahlavi (8 pool buildings, 38 pool photos, 3 example buildings (need 15, 60, 4)); Qajar (12 pool buildings, 55 pool photos, 5 example buildings (need 15, 60, 4))

| style | shape | strict P@20 | 95% interval | lenient P@20 | 95% interval | AP | trials |
|---|---|---|---|---|---|---|---|
| Art Deco | A | 0.522 **below bar** | 0.424-0.617 | 0.522 | 0.424-0.617 | 0.308 | 50 |
| Art Deco | B | 0.704 **below bar** | 0.632-0.768 | 0.704 | 0.632-0.768 | 0.422 | 50 |
| Art Deco | C | 0.732 **below bar** | 0.699-0.764 | 0.732 | 0.699-0.764 | 0.462 | 50 |
| Baroque | A | 0.635 **below bar** | 0.568-0.697 | 0.635 | 0.568-0.697 | 0.308 | 50 |
| Baroque | B | 0.635 **below bar** | 0.562-0.706 | 0.635 | 0.562-0.706 | 0.366 | 50 |
| Baroque | C | 0.725 **below bar** | 0.671-0.778 | 0.725 | 0.671-0.778 | 0.455 | 50 |
| Beaux-Arts | A | 0.484 **below bar** | 0.389-0.582 | 0.484 | 0.389-0.582 | 0.303 | 50 |
| Beaux-Arts | B | 0.538 **below bar** | 0.450-0.632 | 0.538 | 0.450-0.632 | 0.338 | 50 |
| Beaux-Arts | C | 0.556 **below bar** | 0.491-0.621 | 0.556 | 0.491-0.621 | 0.303 | 50 |
| Brutalist | A | 0.607 **below bar** | 0.574-0.639 | 0.785 | 0.734-0.834 | 0.466 | 50 |
| Brutalist | B | 0.583 **below bar** | 0.540-0.626 | 0.752 | 0.704-0.794 | 0.512 | 50 |
| Brutalist | C | 0.651 **below bar** | 0.608-0.692 | 0.827 | 0.784-0.863 | 0.546 | 50 |
| Byzantine | A | 0.855 **below bar** | 0.810-0.898 | 0.855 | 0.810-0.898 | 0.621 | 50 |
| Byzantine | B | 0.928 | 0.902-0.952 | 0.928 | 0.902-0.952 | 0.674 | 50 |
| Byzantine | C | 0.959 | 0.942-0.974 | 0.959 | 0.942-0.974 | 0.713 | 50 |
| Colonial Revival | A | 0.204 **below bar** | 0.148-0.266 | 0.377 | 0.317-0.439 | 0.159 | 50 |
| Colonial Revival | B | 0.288 **below bar** | 0.226-0.349 | 0.446 | 0.388-0.504 | 0.193 | 50 |
| Colonial Revival | C | 0.433 **below bar** | 0.365-0.500 | 0.559 | 0.496-0.621 | 0.248 | 50 |
| Federal | A | 0.480 **below bar** | 0.403-0.552 | 0.508 | 0.438-0.573 | 0.267 | 50 |
| Federal | B | 0.676 **below bar** | 0.631-0.718 | 0.693 | 0.650-0.735 | 0.357 | 50 |
| Federal | C | 0.706 **below bar** | 0.659-0.745 | 0.717 | 0.675-0.755 | 0.376 | 50 |
| Gothic Revival | A | 0.248 **below bar** | 0.172-0.331 | 0.248 | 0.172-0.331 | 0.191 | 50 |
| Gothic Revival | B | 0.338 **below bar** | 0.255-0.419 | 0.338 | 0.255-0.419 | 0.218 | 50 |
| Gothic Revival | C | 0.511 **below bar** | 0.428-0.593 | 0.511 | 0.428-0.593 | 0.277 | 50 |
| Modern | A | 0.239 **below bar** | 0.166-0.315 | 0.472 | 0.370-0.575 | 0.153 | 50 |
| Modern | B | 0.255 **below bar** | 0.194-0.318 | 0.505 | 0.423-0.589 | 0.170 | 50 |
| Modern | C | 0.301 **below bar** | 0.254-0.351 | 0.646 | 0.584-0.703 | 0.210 | 50 |
| Ottoman | A | 0.480 **below bar** | 0.371-0.593 | 0.480 | 0.371-0.593 | 0.380 | 50 |
| Ottoman | B | 0.523 **below bar** | 0.436-0.621 | 0.523 | 0.436-0.621 | 0.429 | 50 |
| Ottoman | C | 0.610 **below bar** | 0.518-0.700 | 0.610 | 0.518-0.700 | 0.515 | 50 |
| Postmodern | A | 0.511 **below bar** | 0.407-0.611 | 0.511 | 0.407-0.611 | 0.299 | 50 |
| Postmodern | B | 0.479 **below bar** | 0.388-0.563 | 0.479 | 0.388-0.563 | 0.305 | 50 |
| Postmodern | C | 0.685 **below bar** | 0.617-0.747 | 0.685 | 0.617-0.747 | 0.411 | 50 |
| Queen Anne (US) | A | 0.800 **below bar** | 0.723-0.867 | 0.800 | 0.723-0.867 | 0.525 | 50 |
| Queen Anne (US) | B | 0.927 | 0.909-0.943 | 0.927 | 0.909-0.943 | 0.605 | 50 |
| Queen Anne (US) | C | 0.957 | 0.946-0.967 | 0.957 | 0.946-0.967 | 0.627 | 50 |
| Renaissance Revival | A | 0.322 **below bar** | 0.264-0.375 | 0.424 | 0.352-0.495 | 0.126 | 50 |
| Renaissance Revival | B | 0.362 **below bar** | 0.307-0.414 | 0.518 | 0.453-0.585 | 0.159 | 50 |
| Renaissance Revival | C | 0.455 **below bar** | 0.412-0.499 | 0.659 | 0.608-0.709 | 0.209 | 50 |
| Romanesque Revival | A | 0.636 **below bar** | 0.564-0.705 | 0.684 | 0.611-0.749 | 0.344 | 50 |
| Romanesque Revival | B | 0.730 **below bar** | 0.676-0.780 | 0.763 | 0.712-0.810 | 0.429 | 50 |
| Romanesque Revival | C | 0.825 **below bar** | 0.788-0.865 | 0.869 | 0.838-0.900 | 0.505 | 50 |
| Russian Revival | A | 0.969 | 0.941-0.991 | 0.969 | 0.941-0.991 | 0.840 | 50 |
| Russian Revival | B | 0.996 | 0.989-1.000 | 0.996 | 0.989-1.000 | 0.892 | 50 |
| Russian Revival | C | 1.000 | 1.000-1.000 | 1.000 | 1.000-1.000 | 0.903 | 50 |
| Tudor Revival | A | 0.681 **below bar** | 0.600-0.764 | 0.681 | 0.600-0.764 | 0.372 | 50 |
| Tudor Revival | B | 0.753 **below bar** | 0.694-0.809 | 0.753 | 0.694-0.809 | 0.436 | 50 |
| Tudor Revival | C | 0.845 **below bar** | 0.808-0.879 | 0.845 | 0.808-0.879 | 0.480 | 50 |
