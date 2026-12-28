# First-pass task (same for every worker)

1. Read completely first and follow exactly: /Users/jacc/Desktop/Personal/Projects/photo-finder/eval/data/v2/briefs/prefilter.md
2. Open each sheet image named in your task message with the Read tool, one at a time, in order. Sheets are in the folder named in your task message, named like q1-0001.jpg (prefix, dash, four-digit number).
3. Write one CSV row per photo to the output file named in your task message: header exactly `photo_id,answer`; answer is exactly one of yes, no, unsure. Example rows (use the prefix of your own sheets):
   photo_id,answer
   q1-0101-1,yes
   q1-0101-2,unsure
   Append rows after each sheet so work is not lost. Skip empty cells (a sheet can hold fewer than 4 photos).
4. Open no other file in that folder and no CSV other than your output. Do not guess from file names. If a sheet cannot be opened, write `unsure` for its 4 cells.
5. Run the Check in your task message; it must pass before you finish. Reply with only the row count.
