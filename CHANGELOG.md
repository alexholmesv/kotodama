# Kotodama Changelog

All notable changes to Kotodama are documented here.
Format: [SemVer](https://semver.org/) — MAJOR.MINOR.PATCH

---

## [0.0.1] — 2026-06-04

### Fixed
- **Classes & Cohorts Calendar** — Restored week/month calendar views in BigYes instance
  - Route `vessel_engine/routes.py:classes()` was incomplete; missing calendar context variables
  - Added full calendar builder supporting both week view (default) and month view
  - Query param parsing: `?view=month`, `?week_start=YYYY-MM-DD`, `?month_start=YYYY-MM-DD`
  - Transform active classes into session display objects (title, time, enrolled count)
  - Build 7-day week grid with navigation (prev/next week, today button)
  - Build 6-week month grid with adjacent month dates (grayed out)
  - Proper date calculations using native Python datetime (handles year boundaries)
  - Calendar now renders correctly in `instances/bigyes/templates/classes.html`
  - Commit: `e985277`

---

## [Unreleased]

### Added

### Changed

### Fixed

### Removed
