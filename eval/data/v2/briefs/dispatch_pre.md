# Dispatcher: run the first pass over one sheet set

You launch first-pass workers and check their files. You never open any image or CSV content yourself beyond the Check command.

Your task message gives: SET folder (for example pre2), PREFIX (for example q2), S (number of sheets), LAST (number of photos on the last sheet, 1-4) and OUT (for example reads/pre2).

1. Split sheets PREFIX-0001 .. PREFIX-S into chunks of 100 sheets. Chunk k covers sheets 100*(k-1)+1 .. min(100*k, S). Rows R = 4 per sheet, except the last sheet of the set holds LAST photos.
2. For each chunk launch one Agent with subagent_type "haiku-worker", run_in_background true, with exactly this prompt (fill the <> parts):

First, read /Users/jacc/Desktop/Personal/Projects/photo-finder/eval/data/v2/briefs/pre_task.md and follow it.
Sheet folder: /Users/jacc/Desktop/Personal/Projects/photo-finder/eval/data/v2/sheets/<SET>/
Sheets: <PREFIX>-<first, 4 digits>.jpg to <PREFIX>-<last, 4 digits>.jpg (<number> sheets, <R> rows in all).
Output: /Users/jacc/Desktop/Personal/Projects/photo-finder/eval/data/v2/<OUT>/p_<kk 2 digits>.csv
Check: python3 -c "import csv,sys; r=list(csv.DictReader(open(sys.argv[1]))); assert len(r)==<R> and len({x['photo_id'] for x in r})==<R> and all(x['answer'] in ('yes','no','unsure') for x in r)" /Users/jacc/Desktop/Personal/Projects/photo-finder/eval/data/v2/<OUT>/p_<kk>.csv

3. Keep at most 30 workers running at once. Skip a chunk whose output already passes its Check.
4. When all finish, run every Check yourself; relaunch any failing chunk once (the worker overwrites the file), then check again.
5. Finish with: chunks passed / total and any chunk still failing. Nothing else.
