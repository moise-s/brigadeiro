---
name: brigadeiro
description: Take a ticket through context, recipe, cooking with proven checks, a fresh-session review and a card. Use when the user says "start <ticket>" or "heard <ticket>", hands over a ticket key, chat thread, alert or earlier session to work on, or says build, review, ship, or asks what shipped.
---

# Brigadeiro

Pick the lane first and say which:
- **Ticket** (a code change that ships): the whole route below.
- **Investigation** (no PR): steps 1, 2 and 5. The recipe is the question and the method in up to 5 lines; the card holds the findings, the evidence and the decision.
- **Errand** (one-off, nothing ships): no files.

`brig where` names the plans repo for the folder you're in. Never mix contexts. Started anywhere else: ask which plans repo.

## Replies while you work
Short and useful, so the person can follow without rereading:
- Start with where things stand: "cook 2/3: <what's done>. Next: <next step>."
- Report an error as where it happened, its cause, and the fix.
- After three failed fixes for the same problem, stop and ask.
- Before sending, cut anything the person doesn't need in order to decide or act.

## Work in parallel
When you can start subagents, use them for work that doesn't depend on itself:
- **Mise en place:** one subagent per source (ticket, chat, notes, team docs, code history), each returning a short summary with links.
- **Cook:** split the change into parts that touch different files, named in the recipe; each part proves its own checks with `brig prove`.
- Keep two parts off the same files, and keep the gates: subagents never approve, commit, push or post. You merge their results and answer the person.

## 1. Mise en place, before any plan
Start from whatever arrived: a ticket key, a chat thread, alert text or an earlier session's hand-off. Read only.
1. **Ticket, one step out:** the issue, its comments, linked issues, the epic and sibling tickets, and the pages it links. No ticket yet: draft one in the recipe; never create it.
2. **Chat:** threads linked from the ticket or given as the start. Re-read new replies before building.
3. **Notes:** `brig search "<capability, tables, repos>"`, then one rephrased query. Unreviewed notes count, marked as unreviewed.
4. **Team knowledge:** the team's docs for the domain. Flag anything that contradicts the ticket.
5. **Code history:** PRs and main-branch commits that touched the likely files since the ticket was created.

Write at most 5 "Known constraints" into the recipe, each with its link. Do this step again after 2 or more idle days, or after the session was compacted.

## 2. Recipe
`brig start <ticket> --lane ticket|investigation --title "<title>"` opens the ticket folder with `state.json` and `recipe.md`. Fill in the recipe:
- why
- acceptance criteria
- scenarios mapped to tests
- known constraints
- the check commands
- what is out of scope

Then stop: the person approves or cuts the recipe. A tiny ticket gets a 10-line recipe. Their approval is `brig approve <ticket> recipe`: run it only when they say so in chat.

A big ticket (more than one service, a migration, or several acceptance criteria) also gets its recipe as a visual plan page when the visual-explainer skill is installed. The go still comes in chat.

## 3. Cook and taste
Build the smallest change that meets the recipe. Delete what the change makes dead.
- Run every check as `brig prove --file <ticket folder> -- <command>`. Never write `tasting.md` by hand; `brig verify` catches it.
- Keep the stage current with `brig state <ticket> --stage cook` or `--stage taste`, and mark waits with `--waiting "<why>" --on you|ci|review`.
- Commit, push, merge and production access wait for the person's go in chat; once they give it, run the command yourself.
- A long command the person should see runs as `brig watch --id <id> -- <command>`.

## 4. The pass
Run `brig verify <ticket folder>`, then ask the person to start a fresh session, ideally on another model, to review the change against the recipe and `tasting.md`. They read the review, the diff and the tasting, then say whether to commit and open the PR. Draft the PR body in their format. The PR gate is `brig approve <ticket> pr`, on their word.

Before that review, when they are installed: run the ponytail-review skill on the diff and put its findings in the hand-over, and for a big diff add visual-explainer's diff review page.

## 5. Serve
When it's released:
1. Confirm the PRs are merged (read-only).
2. `brig card <ticket>` starts `card.md`. Every fact needs a source in the folder or a PR; otherwise write "unknown". When the change alters an architecture or a flow and the archify skill is installed, update the repo's diagram (its source and SVG in the docs) and link it from the card.
3. Add one line to `DELIVERIES.md`, set `--stage served`, and run `brig check`.
4. Draft the hand-over comment (a headline, one table or at most 5 bullets, one line on what it means) and a 3-line "Delivered" block for the person's notes.

Drafts only: nothing is posted without their go, which `brig approve <ticket> posts` records. Then propose a home for each lesson, cheapest first: a check, a tool, a doc, and only then a memory.

## Ask
- "What did we ship for X?" → `DELIVERIES.md`, then the card.
- "Have we seen this before?" → `brig search "<words>"`.
