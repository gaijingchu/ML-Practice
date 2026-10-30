# UI restyle away from the generic AI look

The page used the patterns people online name as tells of Claude made UIs. Those
were a cream page background, serif headings next to Inter body text, soft
shadows on every card, pill shaped tabs and buttons, uppercase tracked labels, a
gradient progress bar and an icon tile next to the title.

- The four palette colours from DESIGN.md are kept, but with new roles. The page
  is off-white, the header is ink, cream only marks highlights (chosen recipe,
  diet fit) and mustard is for primary actions and selections.
- Type is IBM Plex Sans, with IBM Plex Mono for every number (prices, times,
  stats, timers, step numbers, ratings). No serif and no italics.
- Flat surfaces with 1px borders, 4 to 6px corners, no shadows.
- Tabs and the stepper are underlined text instead of pills. Labels are sentence
  case. The progress bar is a solid ink line. The logo tile is gone.
- Only CSS, the font link and the logo markup changed. No behaviour changed.
