# brain/ — what Acme's team tells us

This folder holds everything we learn from Acme's people: every email we send, every reply, and what we take out of it. The goal is to understand how they really work — their steps, their tools, their pain — so we build what they would actually use and can say in the pitch "we asked, and this is what we learned".

## The loop

1. **Ask.** Write a draft in `drafts/`. Every question has a reason: which assumption in [PRODUCT.md](PRODUCT.md) or which open item in [QUESTIONS.md](QUESTIONS.md) it tests.
2. **Send.** A teammate sends it from the registered team address (`2koteamlio@gmail.com`). Move the draft into `threads/` as the first message of the thread.
3. **Log the reply.** Paste the reply word for word into the same thread file. Never edit a reply.
4. **Extract.** Under the reply, write the points it gives us. Then update:
   - [INSIGHTS.md](INSIGHTS.md) — the main points, each with who said it and a link to the thread
   - [WORKFLOWS.md](WORKFLOWS.md) — the steps of a process as they describe it
   - [PEOPLE.md](PEOPLE.md) — what this person owns, what they care about, what to ask them next
   - [QUESTIONS.md](QUESTIONS.md) — tick what was answered, add what the reply opened
5. **Decide.** If an answer changes what we build, change [PRODUCT.md](PRODUCT.md) and say why.

## Files

| File | What it holds |
|---|---|
| [PRODUCT.md](PRODUCT.md) | What we think our product is, and which assumptions still need a customer's yes |
| [PEOPLE.md](PEOPLE.md) | Who is who at Acme and at the suppliers, what to ask each of them, and where we stand with them |
| [INSIGHTS.md](INSIGHTS.md) | The main points, by theme, each with source |
| [WORKFLOWS.md](WORKFLOWS.md) | Their processes step by step, as told by them |
| [QUESTIONS.md](QUESTIONS.md) | Open questions, who to ask, status |
| `threads/` | One file per email thread: what we sent, what came back, what we took from it |
| `drafts/` | Emails not sent yet |
| `templates/` | Empty thread file to copy |

## Rules

- **Their words stay their words.** Quote replies exactly. Our reading goes under the reply, marked as ours.
- **Every point has a source.** Person, date, thread file. "Felix said" without a link does not count.
- **Data claims get checked.** If someone says something the data can confirm or contradict, say which in the insight (see `Karim/DATA_ANALYSIS.md`).
- **How they behave** (from the challenge brief): they answer what we ask and do not volunteer. They like it when we have clearly read the data. They do not speak for suppliers. Talking to them does not change the data.
- **Hackathon data only.** Names, addresses and quotes here come from the Acme challenge. Do not share them outside the team.

## Naming

`threads/YYYY-MM-DD_person_topic.md`, e.g. `threads/2026-12-11_felix_shortages.md`.
