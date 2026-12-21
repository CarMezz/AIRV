# AirV Video Editing Rules

- Always `probe` input media before cutting, resizing, or building a timeline.
- Never overwrite source input files; write outputs to a separate path.
- Prefer non-destructive JSON timeline projects (`create_project` + `render_project`) for multi-step edits so changes remain reversible.
- Use `contact_sheet` instead of extracting dozens of individual frames when visually scanning a video.
- Always run `probe` on the final rendered file to confirm duration, resolution, and audio stream integrity.
