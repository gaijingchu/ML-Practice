# Reset all data button

- Settings has a **Reset all data** button. After a confirm prompt it calls
  `POST /api/reset` and reloads the page.
- The endpoint deletes every session, the saved settings and every file in
  `data/uploads`. Harness state in `data/dsh_home` is kept.
- Covered by `test_reset_deletes_all_data`.
