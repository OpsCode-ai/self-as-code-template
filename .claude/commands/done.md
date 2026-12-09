---
title: "/done: Finish a work session"
type: guide
audience: internal
---

# /done: Finish a work session

One minute. Check the files, write your note for next time, save, send it to
GitHub.
Nothing you did today stays only on this laptop.

## Steps

### Step 1: Where you stand, then what changed

Say where they stand first, in one line, before anything else:

```bash
python3 scripts/oac-worktree.py where
git status --porcelain
git rev-list --count HEAD..origin/main
```

> You're in this session's folder (`<short>`, on `<branch>`): 3 files to save,
> and up to date with main.

or, with no session folder, 'You're in your main folder: 3 files to save.'
Plain words: say 'session folder', never 'worktree'.

Then the detail:

```bash
git diff --stat
```

List what this session actually touched. Anything you cannot account for,
leave alone and mention it. Never `git add .` or `git add -A`: stage by path.

If nothing changed, say so. In a session folder whose saves are already home
in main, nothing is left to do but the question in step 7: ask it now
('All of your work is home in main, and up to date. Close this session's
folder, or keep it open for more work?') and stop.

### Step 2: A big piece of work?

If the session added a new command, a new script, a new decision or a new
folder, and there is no `YYYY-MM-DD-*.md` for today in the build-log folder,
offer `/build-log` once. It is an offer, not a gate. The folder is
`build-logs/` in a business and `evidence/build-logs/` in a private space,
where a build log is evidence like everything else you keep.

### Step 3: Update the lists

- A new file in `decisions/` gets a row in `decisions/README.md`.
- A new folder under `context-core/` gets a row in `context-core/README.md`.

### Step 4: Check the files

```bash
python3 scripts/oac-validate.py --changed
```

Every document carries `title`, `type` and `audience`, with lists in flow
style. Fix level 1 findings on files this session wrote. Leave files it did not
touch. The pre-commit hook checks the same thing and blocks a new document
below level 1, so fixing it here saves a second round.

### Step 5: Write the note for next time

**The questions and the close come from the saved method, by version:**

```bash
python3 scripts/sac-brain.py section done      # a private space
python3 scripts/oac-brain.py section done      # a business
```

It prints the lines steps 5, 5a, 5b, 7 and 8 say, in order. Say them from
there, each filled from the files. If it exits 1 (no saved copy yet, or an
older version without the section), the lines in those steps stand; they
are the same words.

Follow `.claude/commands/task-bridge.md` for the file shape. You were there for
the session, so draft it without asking:

1. Handle from `git config user.name`.
2. If the log's `current.md` carries a `date:` that is not today, move it
   to its older-days place first: `evidence/days/{that-date}.md` in a private
   space, `team/{handle}/logs/{that-date}.md` in a business. Never overwrite
   an archived day.
3. Append a `### HH:MM` entry: what happened, one short paragraph.
4. Replace the Roll-forward only if this session produced a real next step.

Ask exactly one question, and only at the end of the day:

> Anything for tomorrow that is not already written down as next?

### Step 5a: The floor, one word per line (a private space only)

Read `## the floor` in `self-as-code.md`. Each `Value:` line is one value with
its worst-day line. If there are none, or this is a business, skip this step.
Otherwise ask once, naming every value in the order the plan lists them:

> Your floor today: {name}, {name}, {name}. A yes or a no for each.

Write the answers as the last line of today's entry, in the same order:

```
Floor: {name} yes · {name} no · {name} yes
```

One line, nothing else. If they do not answer, write nothing: a floor nobody
checked is not a no. The message at the top of the next session counts the
days held and names what slipped most.

### Step 5b: Each goal, one word (a business only)

```bash
python3 scripts/oac-goals.py due
```

It lists the goals the owner's plan sent here whose last word is a week old
or more, with what this repo saved since. If it says nothing is due, or this
is a private space, skip this step. Otherwise ask once, naming each goal:

> {The goal}. Last word '{status}' on {date}, and {n} saves here since. Not
> started, on track, at risk, done or dropped?

Write each answer as they give it:

```bash
python3 scripts/oac-goals.py set <goal id> "<status>"
```

Only the status and today's date change. Include the goals file in the
commit. The owner's plan reads those two back and nothing else, so the word
written here is what their check-in says about this business.

In a team's own repo (its `.oac/manifest.yml` says `spoke:`), `due` lists only
that team's goals, and the answers go back to the owners when they pull the
team's work in. In the business's main repo, when
`context-core/strategic-identity/teams/` exists, also run
`python3 scripts/oac-goals.py tree --write` and include
`context-core/strategic-identity/roll-up.md` in the commit: each company goal
with the team goals under it.

### Step 5c: Refresh your usage page

```bash
python3 scripts/oac-usage-report.py --write
```

Writes `usage.md` beside the log (`evidence/days/` in a private space,
`team/{handle}/` in a business) from the statusline's ledger on this machine:
sessions, hours, cost, tokens by month. Cost is Claude Code's own figure, not
a bill. Include the file in the commit. If the script is missing, skip this
step and say so.

### Step 6: Commit

Follow the `/commit` steps (`.claude/commands/commit.md`): the same command the
person types, so the git lives in one place. Stage by path: each file this
session changed, plus your note from step 5, the goals file if step 5b wrote
it, and the usage page from step 5c.
The message takes this format:

```
{Action}: {brief description}

- {one bullet per significant change}
```

Actions: `Add`, `Update`, `Remove`, `Fix`, `Docs`.

```bash
git add -- {each path this session changed} {the log's current.md} {its usage.md} {goals.md, if step 5b wrote it}
git commit -m "$(cat <<'EOF'
{message}
EOF
)"
```

The pre-commit hook runs: a secret scan if gitleaks is installed, the
owner-audience check, and the frontmatter check. If it blocks, read what it
says and fix that. Do not reach for `--no-verify`.

### Step 7: Bring it home, and push to GitHub

```bash
python3 scripts/oac-worktree.py where
```

**It says `main <path>`:** there is no session folder. Go straight to the
push below.

**It says `session <short> <branch> <path>`:** today's saves are on
`<branch>`, in this session's own folder (`/start` step 4b). Bring them home
to `main`, then close the folder. Say it as you do it: 'Bringing today's work
back to your main folder.'

1. **Leave the folder:** the `ExitWorktree` tool, `action: "keep"`. This
   session is back in the main folder.

   If it says there is no worktree session to leave, this session began
   inside the folder (Claude Code was opened there). Do not close it:
   removing the folder a session started in breaks Claude Code's checks
   until it restarts. Run the `/push` steps from here, so the branch is on
   GitHub, and say: 'Saved on `<branch>` and on GitHub. Your next `/start`,
   in the main folder, brings it home.' Then go to step 8.
2. **Bring down the latest:** the `/pull` steps.
3. **One person:** `git merge --no-edit <branch>`. If git stops because the
   same lines changed in both places, run `git merge --abort`, show them the
   two versions and let them choose. Never guess.
   **More than one person:** follow 'One person, then two' below instead,
   from its step 2. Their branch goes to `main` by pull request, never by a
   merge here.
4. **Say it, then ask.** First the statement: 'All of today's work is home
   in your main folder, and up to date.' Then the question, every time:

   > Close this session's folder, or keep it open for more work?
   >
   > - **Close it.** Most days this is the answer
   > - **Keep it open.** For more work on it next time

   On **Close it**:

   ```bash
   python3 scripts/oac-worktree.py close <short>
   ```

   It refuses if anything is unsaved or not home yet, and says what. Sort
   that out. Never force it.

   On **Keep it open**: touch nothing, and say 'Kept `<short>`. Your next
   `/done` asks again.'

**Then push.** Say it plainly as you do it: 'Pushing today's work to GitHub,
so it is backed up and on every device.' Git is part of the method here, so
the person should always know when it runs.

Run the `/push` steps (`.claude/commands/push.md`). It pulls first if GitHub
has work this laptop does not, and it never forces.

**No copy on GitHub yet:** the commit is safe on this laptop and nowhere else.
Say so plainly.

- **A private space** (`plane: self`): offer `/github`, which makes a private copy
  now (`.claude/commands/github.md`). On a no, leave it for next time.
- **A business** (`plane: business`): point at the GitHub step of the
  install order (`/oac` step 5) and stop here. Do not create a remote from this
  command; the business's repo names and who can see them are decided there.

**Then the rest of this laptop.** Today's work is pushed; check nothing else
is waiting:

```bash
python3 scripts/oac-sync-check.py --no-fetch --risks
```

If another branch has work that is not on GitHub, say so in plain words and
offer to send it: 'Your branch from Tuesday has 2 saves that are only on this
laptop. Send them to GitHub too?' On a yes, push that branch without
leaving this one: `git push -u origin <branch>`. Say what went. Never merge
it or delete it here. If everything is
saved, say nothing about it.

### Step 8: Close

```
Saved: {n} files. {message first line}
Brought home to main, and the session folder closed | Brought home to main, and {short} kept open as you asked | Kept in {short}: your next /start brings it home
Sent to GitHub ({remote}) | Not sent: no copy on GitHub yet
Everything else on this laptop: saved | {n} branch(es) still only here
Your note for next time is written. Next: {roll-forward}
```

## One person, then two

While you are the only person in this repo, step 7 merges your session's
branch into `main` on this laptop and pushes. That is correct, and it is all
this command does.

**When `team/` has more than one person** (a business with two founders, or
anyone who joined through `python3 scripts/oac-hub.py join`), nobody merges
into `main` on their own laptop:

1. Be on your own branch. A session folder already is, `<handle>/<short>`.
   Working in the main folder instead (no session folder), run
   `python3 scripts/oac-hub.py branch` first; it makes or switches to
   `<handle>/<date>` and carries your uncommitted work along.
2. Commit by path on that branch, as above, then push it:
   `git push -u origin <branch>`. This works from the main folder too.
3. Open the pull request and merge it, unless the business has asked for a
   review first:
   `gh pr create --head <branch> --fill --base main && gh pr merge <branch> --merge`.
   No `--delete-branch`: whether the branch goes is the person's call (steps 5
   and 6).
4. Back to `main` and up to date: `git pull --ff-only` in the main folder
   (`git switch main` first if you worked there on a branch). Then close the
   session folder, step 7's item 4. Its branch is on GitHub, so `close`
   leaves the branch for the question below.
5. **A log-only branch tidies itself.** Read what the pull request touched:

   ```bash
   gh pr view <branch> --json files --jq '.files[].path'
   ```

   When every path is your own log (`team/<handle>/current.md`,
   `team/<handle>/logs/*.md`, `team/<handle>/usage.md`), nobody needs the
   branch again once it merges, so do not ask: `git branch -d <branch>`, then
   `git push origin --delete <branch>`, and say it in one line: 'Tidied
   `<branch>`: log only, merged.' If git says the branch is not fully merged,
   keep it and say so. One other file in the pull request and it is not
   log-only; it gets the question below like any other branch.

6. Ask once, in plain words, only after the merge landed, and only about a
   branch that is not log-only:

   > Your work is in the shared copy now. Will you come back to this branch
   > for more work?
   >
   > - **No, tidy it away.** Most days this is the answer
   > - **Yes, keep it.** For work you will pick up again on this branch

   On **No**: `git branch -d <branch>`, then `git push origin --delete <branch>`.
   `-d`, never `-D`: if git says the branch is not fully merged, something on
   it never reached the shared copy, so keep it and say so. If GitHub already
   removed its copy, say that and carry on.
   On **Yes**: touch nothing. Next time, `/start` with the same name opens a
   folder on it again, where you left it.

   If the pull request is still waiting for a review, do not close the
   session folder (`close` would refuse: its saves are not in main yet), but
   never go quiet about it. Say where it stands: 'Your pull request is waiting
   for a review. Your work is saved on GitHub, and this session's folder
   stays until it's merged. The next `/done` after the merge asks whether to
   close it.'

   The next `/start` opens a fresh folder either way.

Say what happened in plain words: 'saved on your branch, merged into the
shared copy, pulled back down, and your branch tidied away' (or 'kept for
later'). Two people editing the same file on the
same day can still clash; when the merge says so, show them the two versions
and let them choose, never guess. Access by role, for staff who should see
only part of the repo, comes later from OpsCode.

## Rules

- Stage by path. A blanket add takes files you did not mean to commit.
- Never commit `.env`, credentials, or anything `audience: owner`. The hook
  blocks the last two; the first is on you.
- Your note for next time goes in the same save as the work it describes.
