# Photo upload bug fixes

- Pantry uploads use a request UUID so requests within the same second cannot
  overwrite photos before the agent copies them into its workspace.
- Photo conversion runs inside the generation error handler so a failed image
  decode reports the error, stops the waiting game, and reenables Suggest.
- Verified with five passing app tests, including a fixed-time upload regression,
  and a JavaScript check of generation with a rejected image conversion.
