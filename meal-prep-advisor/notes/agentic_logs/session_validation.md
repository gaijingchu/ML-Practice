# Session validation and receipt uploads

- Receipt filenames are sanitized and prefixed with a UUID so directory names
  cannot break uploads and repeated filenames do not overwrite earlier photos.
- Missing sessions return 404 before writes or receipt uploads.
- Out of range recipe indexes and empty session updates return 400 without
  changing the session.
- Five focused regression cases pass in tests/test_session_validation.py.
- The concurrent stage changes finished during review. All 13 tests now pass,
  including the existing session flow and export tests. Git diff checks pass.
- Ruff could not run because it was unavailable locally and package downloads
  failed with a DNS error.
