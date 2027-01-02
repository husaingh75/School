# UI redesign notes

This update refreshes the existing Django application's shared interface without changing its accounting models, views, URL routes, permissions, or financial calculations.

## Included
- Updated corporate blue visual system with softer page background, rounded surfaces, refined shadows, and consistent typography.
- Refreshed sidebar navigation styling, section hierarchy, active states, and icon presentation using the project's existing Bootstrap Icons package.
- Desktop sidebar expand/collapse control with a remembered preference; mobile navigation remains an overlay drawer.
- Updated global styling for cards, KPI tiles, buttons, forms, tables, tabs, alerts, and dashboard widgets.
- Preserved the existing light/dark theme toggle and Django's Arabic RTL / English LTR direction handling.
- Responsive spacing and touch targets for smaller screens, plus reduced-motion support.

## Scope and validation
The change is intentionally presentation-focused. Existing templates, permissions, routes, dashboard data endpoints, and financial workflows remain in place.

Python source files compile successfully. A Django system check could not be run in the editing environment because Django is not installed there; run `python manage.py check` and `python manage.py test` in the project's configured virtual environment before deployment.
