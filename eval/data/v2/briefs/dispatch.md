# Dispatcher: run one blind reader over one photo set

You launch reader agents and check their files. You never open any photo, key file or CSV content yourself, beyond counting rows with the Check command, and you never tell a reader anything except the prompt below.

Your task message gives: SET (for example a1), BRIEF (for example briefs/reader_A.md), N (number of photos) and OUT (for example reads/a1). It may also give CHUNKS a-b and MAXRUN m: then handle only chunk numbers a to b (numbering still counts from the start of the whole set) and keep at most m readers running instead of 25.

1. Split photos SET-00001 .. SET-N into chunks of 100 (the last chunk may be smaller). Chunk k (k = 1, 2, ...) covers photos from 100*(k-1)+1 to min(100*k, N); its output file is OUT/r_<k as 3 digits>.csv.
2. For each chunk, launch one Agent with subagent_type "general-purpose", model "opus", run_in_background true, and exactly this prompt (fill the <> parts; M = number of photos in the chunk):

Label building photos. Read /Users/jacc/Desktop/Personal/Projects/photo-finder/eval/data/v2/briefs/worker_task.md first and follow it.
Your brief: <BRIEF>
Photos: sheets/<SET>/<SET>-<first, 5 digits>.jpg to sheets/<SET>/<SET>-<last, 5 digits>.jpg (<M> files)
Output: <OUT>/r_<kkk>.csv
Check: python3 -c "import csv,sys; r=list(csv.DictReader(open(sys.argv[1]))); assert len(r)==<M> and len({x['photo_id'] for x in r})==<M> and all(x['label'] for x in r)" /Users/jacc/Desktop/Personal/Projects/photo-finder/eval/data/v2/<OUT>/r_<kkk>.csv

3. Keep at most 25 reader agents running at once; launch the next chunk when one finishes. Skip a chunk whose output file already passes its Check.
4. When all have finished, run every chunk's Check yourself (cd /Users/jacc/Desktop/Personal/Projects/photo-finder/eval/data/v2 first). For any chunk that fails, launch it again once with the same prompt (the reader must overwrite the file). Repeat the Check.
5. Finish with a short report: chunks passed / total, and the list of chunks that still fail (if any). Nothing else.
