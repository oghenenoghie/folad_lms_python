# CBT web frontend

Next.js app in `frontend/`, separate from the Django API. It reaches Django only through the REST API: server components and server actions call it with the session's bearer token, and the browser reaches the candidate endpoints only through `/api/cbt/my/*`, a proxy that is locked to `cbt/my/` paths. Tokens never reach the browser.

## Screens

| Route | Who | What it does |
|---|---|---|
| `/exams` | Student | Assigned exams and their status |
| `/exams/[candidateId]` | Student | Instructions, start or resume |
| `/exams/attempt/[attemptId]` | Student | Timed workspace: server-clock countdown, answer autosave, flags, navigator, submit, auto-submit at expiry, offline queue, proctoring signals |
| `/exams/attempt/[attemptId]/result` | Student | Score; marked provisional while written answers are unmarked |
| `/cbt/exams`, `/cbt/exams/[examId]` | Staff | Publish or archive, candidate status, analytics |
| `/cbt/exams/[examId]/attempts/[attemptId]` | Staff | Mark written answers, see proctoring signals |
| `/cbt/questions` | Staff | Question bank with submit, approve and request-changes |

## Verified (local run, 18 December 2026)

Run against a local Django on Postgres 16 with row-level security, driven in Chrome with Playwright: login, start, answer single/multiple/numeric/long-answer questions, reload mid-exam, flag, submit, result, staff marking and finalisation (12 auto-marked + 8 marked = 20/22), offline answering with sync on reconnect, auto-submit when the clock ran out, proctoring events recorded, and a student refused on staff pages. axe (WCAG 2.2 AA) reported 0 violations on every screen listed. Lighthouse on a production build: accessibility 100 and best practices 100 on three screens, performance 82 to 100. These scripts are not in the repo.

## Not built, or limited by the API

- Matching, ordering, drag and drop, hotspot and label-diagram questions cannot be answered: the API strips their items together with the answer key, and exposes no media URLs. The workspace says so rather than hiding the question.
- Image, audio and video blocks show a placeholder for the same reason.
- Question and instruction HTML is shown as plain text until a vetted sanitiser is added.
- No question editor, exam builder, import screens or exports yet; the staff screens cover review, publishing and marking.
- Live status refreshes on page load; there is no push.
- A `disconnect` signal cannot be sent while offline, so only `reconnect` is recorded.
- The question API has no publish step for approved questions (`approved` to `published`); check whether exams need it.
