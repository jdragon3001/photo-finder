# Reading task (same for every reader)

Base folder: /Users/jacc/Desktop/Personal/Projects/photo-finder/eval/data/v2

1. Read completely, first: your brief (named in your task message) and briefs/taxonomy_for_readers.md. Follow them exactly.
2. Open each photo named in your task message with the Read tool, one at a time. Each file is one photo; look at it carefully.
3. Write one CSV row per photo to the output file named in your task message. Header exactly `photo_id,label,confidence`; photo_id is the file name without `.jpg`; label is one of the allowed labels in your brief; confidence is high, medium or low. Example: `p1-00042,byzantine_orthodox,high`. Write the file in parts as you go (append), so work is not lost; the final file must hold every photo exactly once.
4. Open no other file in the base folder: no CSVs, no key files, no other images or folders. Do not guess from file names. Judge only what you see.
5. Run the Check in your task message; it must pass before you finish. Reply with only the row count.
