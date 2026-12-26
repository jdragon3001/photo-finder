# Column-order reading task (same for every reader)

Base folder: /Users/jacc/Desktop/Personal/Projects/photo-finder/eval/data/v2

1. Read your brief (named in your task message) completely first and follow it exactly.
2. Open each photo named in your task message with the Read tool, one at a time. Each file is one photo; look at it carefully.
3. Write one CSV row per photo to the output file named in your task message. Header exactly `photo_id,order,view,confidence`. photo_id is the file name without `.jpg`; order is one of `doric`, `ionic`, `corinthian`, `none`, `unclear`; view is `close` or `wide`; confidence is high, medium or low. Example: `oa-00042,ionic,close,high`. Append rows as you go so work is not lost; the final file must hold every photo exactly once.
4. Open no other file in the base folder: no CSVs, no key files, no other images or folders. Do not guess from file names. Judge only what you see.
5. Run the Check in your task message; it must pass before you finish. Reply with only the row count.
