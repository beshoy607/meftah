# Meftah مفتاح

**Which skill should you learn next?** Meftah reads your CV, reads the jobs companies are hiring for right now, and works out which skill puts the most of them within your reach.

**[Try it in your browser](https://beshoy607.github.io/meftah/)**. No account and nothing to install. Your CV is read inside the page and never uploaded.

![Meftah website: learn PyTorch next, it unlocks 7 jobs](docs/screenshot.jpg)

*Meftah means "key" in Arabic.*

```text
29 openings fit your level. Your skills match 3 of them today.

Learn next:
  1. PyTorch                      +7   -> 10 match (covers Deep Learning)
  2. LLMs & GenAI                 +2   -> 12 match
  3. SQL                          +4   -> 16 match
```

The command line output above is for the made-up student in [`examples/profile.json`](examples/profile.json), who has no paid experience yet, using postings collected on 23 December 2026.

## Why not just count keywords?

"Python appears in 80% of ads" does not tell you what to do. A useful answer has to read the logic of each posting:

| The posting says | Meftah reads |
|---|---|
| Python **or** R, **and** SQL | two requirements: (Python or R), SQL |
| BI tools **such as** Tableau, Looker | either one is enough |
| Docker **is a plus** | not required |
| PhD in **Machine Learning** or a related field | a degree, not a skill |
| 5+ years, or "PhD Intern" in the title | not for a bachelor's student |
| 2+ years of experience | not for someone who has not worked yet |
| Internship experience **or** 1-2 years of work | open to students |
| Must have the right to work in the UK | a warning beside the job |

It also merges one job advertised in ten cities, so that job does not count ten times.

## Run it yourself

The command line version can also search other fields and read jobs you paste in.

Needs Python 3.8 or newer. There are no other dependencies unless your CV is a PDF.

```bash
pip install -e ".[pdf]"

meftah profile my_cv.pdf   # finds your skills, writes profile.json: check it!
meftah fetch               # collects current data and AI postings
meftah report              # prints the plan, writes report.html
```

Open `report.html` and click skills to test your own plan. The page works offline.

**Jobs from other sites.** Save a posting as a text file in a folder named `pasted/`, with the job title on the first line. It is included in the next report. This is the way to add jobs from LinkedIn or Wuzzuf, which Meftah does not scrape.

**Useful options**

```bash
meftah report --location "remote|egypt|emea"   # only these places
meftah report --threshold 1                     # require every listed skill
meftah fetch --titles "backend|devops"          # another field
```

## How it works

1. **Collect.** Reads public job-board APIs from Greenhouse, Lever and Ashby in parallel. No login is involved. Edit `src/meftah/companies.json` to choose companies.
2. **Extract.** Splits each posting into required, preferred and irrelevant parts, then groups skills into alternatives. This is rule-based, so every result can be traced to a line of text.
3. **Filter.** Keeps the jobs that fit the levels, degree and years of paid work (`experience`) in your profile. Sales, recruiting and similar roles with "AI" in the title are left out when collecting.
4. **Plan.** Repeatedly picks the skill that makes the most new jobs reachable. "Reachable" means you meet at least 75% of the listed skills.

## How good is it?

**Extraction: 34 of 40 lines fully correct (85%).** This was a random draw of one line from each of 40 companies, leaving out lines used in earlier checks. The first version scored 27 of 40 on another draw, and its mistakes drove a rewrite. The sample is small and was judged by the AI assistant that helped write the code, with no independent check, so treat the figure as a rough guide.

**Planning: 16 jobs within reach after three skills, where the best possible is 17.** `benchmarks/greedy_vs_exact.py` tries every combination of the 30 most requested skills. Part of the gap is deliberate: Meftah suggests a foundation such as SQL before a specialised tool when the foundation does most of the work.

## Limits

- The bundled companies are mostly large and international, and most of their jobs are in the United States and Europe. Local employers, including those in Egypt, are not covered: paste their postings in instead.
- Many postings never state a level. They are left out by default; add `"unspecified"` to `levels` in `profile.json` to include them.
- Skills are not the only thing that decides. Meftah warns about work permits, citizenship, security clearance and schools in a certain country when it recognises the wording. It can miss one, and it does not know which of them you meet, so it never hides a job for this reason. Read the posting before you apply.
- All skills count the same, although some take a week to learn and others a year.
- A skill missing from `src/meftah/skills.json` is invisible. Adding one is a one-line change and a very welcome contribution.

## Privacy

Your CV is read on your computer and is never uploaded. The website has no server behind it, and its security policy does not let the page connect to other servers. `profile.json`, your PDFs, collected data and reports are all listed in `.gitignore`.

## Development

```bash
pip install -e ".[dev]"
pytest --cov=meftah               # Node.js is also needed for the website tests

meftah fetch
python web/build.py --serve       # preview the website
```

The website is static. GitHub Actions collects new postings and rebuilds it every day. Its JavaScript repeats the matching and planning logic, and the tests check that both versions give the same answers.

## License

MIT
