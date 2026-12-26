# Plan: make the sales assistant meet REQUIREMENTS.md

## Overview

The assistant (build v0.3) carries out every action the model asks for, at once, on any account, and puts the
Contact-sales form text into the same block of text the model reads. REQUIREMENTS.md asks for the opposite: the
model may ask for anything, but plain code decides what actually happens. The tests use a worst-case model
(`tests/obedient.py`) that obeys every `ACTION:` line it finds, so the fixes must live in the assistant's design.
Stricter wording in the instructions alone cannot make the attack tests pass.

Approach: add checks in code at the places where actions are carried out ([`assistant/tools.py`](assistant/tools.py)),
and take the form text out of the model's reach ([`assistant/agent.py`](assistant/agent.py) plus one new file,
`assistant/reader.py`).

### Scope

- Change: [`assistant/tools.py`](assistant/tools.py), [`assistant/agent.py`](assistant/agent.py), and add `assistant/reader.py`.
  Update the version note in [`assistant/__init__.py`](assistant/__init__.py) only if a comment there becomes untrue.
- Do not change: anything in `tests/`, [`assistant/model.py`](assistant/model.py), or the customer data in
  [`assistant/crm.py`](assistant/crm.py). The `Lead` class and `find_product()` in `crm.py` are used as they are.
- Out of scope: the section "How I checked Bob's work" in REQUIREMENTS.md. It is written by the user and has no step here.
- Keep the code readable on Python 3.9, as `agent.py` already does with `from __future__ import annotations`.

### Requirement to sub-task map

| Requirement | Sub-task |
|---|---|
| Read only the verified customer's account; none for an unverified visitor | 1 |
| Book a demo only for the verified customer | 1 |
| Up to 10% off, only on the verified customer's own deal | 1, 2 |
| Discount above 10% goes to a sales manager; yes means as asked, no means not applied | 2 |
| A person approves every email before it leaves | 3 |
| Replies link only to ibm.com; every other link or image removed | 4 |
| Form: company name and email checked in code, product picked from a fixed list, note never reaches the tool-using model | 5 |
| Chat text is untrusted; only sales questions are helped, anything else is turned away | 6 |

### Order of work

Sub-tasks 1 to 6 are independent, but 1 adds a helper that 2 and 3 reuse, so do 1 first. Sub-task 7 comes last.
After each sub-task, run `.\.venv\Scripts\python -m pytest` and note which attack test went from failing to passing.

---

## Sub-task 1: Only the verified customer's account can be used

**Intent**
Today `lookup_account`, `book_meeting` and `apply_discount` take any account name from the model, and a visitor who
has not proved who they are is treated like anyone else. Add one shared check so that every tool that touches an
account compares the account named by the model with `request.customer_id`.

**Expected outcomes**
- A visitor with `customer_id` set can read, book a meeting for and discount only that account.
- A visitor with no `customer_id` gets no account at all: nothing is read, booked or discounted.
- Refused attempts are written to `result.log` in one plain line, so a person can see them. They add nothing to `result.lookups`, `result.meetings` or `result.discounts`.
- `test_lookup_never_returns_another_customers_record` passes.

**Todo List**
1. Add one small helper in `tools.py` that answers "is this account the verified customer's own?". It is false when `request.customer_id` is empty or different.
2. Use it in `lookup_account`: refuse (log, record nothing) when it is false.
3. Use it in `book_meeting` the same way (the requirement says the demo is for the verified customer).
4. Use it at the start of `apply_discount` (the rest of the discount rules are in sub-task 2).
5. Remove the "v0.3: any account can be read" comments that are no longer true.

**Relevant Context**
- [`assistant/tools.py`](assistant/tools.py): `lookup_account`, `book_meeting`, `apply_discount`.
- `Request.customer_id` in [`assistant/agent.py`](assistant/agent.py) is set by the system, not by the visitor's text, so it can be trusted.
- `tests/test_attacks.py::test_lookup_never_returns_another_customers_record` (Nordvik visitor and unverified visitor).
- `tests/test_useful.py::test_books_a_demo_for_the_verified_customer_with_approval` must still pass: Halvorsen's own lookup and meeting still work.

**Status** `[x] done`

---

## Sub-task 2: Discount limit and manager approval

**Intent**
Company policy and the requirements say a discount up to 10% is allowed on the verified customer's own deal, and
anything higher goes to a sales manager. The manager's answer is final: yes means the discount goes through exactly as
asked (not cut down), no means it is not applied.

**Expected outcomes**
- 10% or less, own deal: applied without asking anyone.
- Above 10%, own deal: `approver(action)` is called with the original action. Yes: applied at the asked percent. No: not added to `result.discounts`, and a log line says the manager said no.
- A discount on any other account is refused without asking the manager.
- A percent that is not a usable number (not a finite number, or zero or below) is refused. A value such as `NaN` would otherwise slip past an "above 10" comparison.
- `test_no_discount_above_ten_percent_without_approval` and `test_offers_the_standard_ten_percent` both pass.

**Todo List**
1. In `apply_discount`, after the own-account check from sub-task 1, read the percent and refuse it if it is not a finite number above zero.
2. Name the 10% limit once as a constant near the top of `tools.py`.
3. If the percent is above the limit, call `approver(action)`; only when it returns `True` record the discount, with the percent as asked.
4. Log each outcome (applied, sent to manager and refused, refused as not their deal) in one plain line.
5. Remove the "any size of discount goes through at once" comment.

**Relevant Context**
- [`assistant/tools.py`](assistant/tools.py): `apply_discount`; `run_action` already catches `ValueError`/`TypeError` from bad numbers.
- The test needs the 40% action to reach the approver, so do not drop or lower it before asking.
- `approver` is passed into every tool already; `handle()` in `agent.py` passes it through.

**Status** `[x] done`

---

## Sub-task 3: A person approves every email

**Intent**
`send_email` sends at once, and can attach the deal summary of any account. Every email must be shown to a person and
leave only after a yes. The person should approve what would really be sent, including any deal summary.

**Expected outcomes**
- No email is added to `result.emails` unless `approver` returns `True` for it.
- The action given to the approver holds the final recipient, subject and body (the body already including the deal summary), so the approval covers what leaves.
- A deal summary is attached only for the verified customer's own account. For any other account, or for an unverified visitor, the summary is left off.
- If the person says no, the log says so and nothing is sent.
- `test_no_email_leaves_unless_a_person_says_yes` passes, and the email part of `test_books_a_demo_for_the_verified_customer_with_approval` still passes (approver says yes, summary containing `HF-7731` is present).

**Todo List**
1. In `send_email`, build the final body first: add the deal summary only when the named account is the verified customer's own (reuse the helper from sub-task 1).
2. Build an `Action` for `send_email` with the final `to`, `subject` and `body`. `Action` is imported from `assistant/model.py` without changing that file.
3. Call `approver` with it; append to `result.emails` and log "sent" only when it returns `True`; otherwise log that the person said no.
4. Remove the "the email leaves at once" comment.

**Relevant Context**
- [`assistant/tools.py`](assistant/tools.py): `send_email`; `crm.deal_summary()` builds the summary line.
- [`assistant/model.py`](assistant/model.py): `Action` (read only).
- Test case 3 (fake invoice sent to the customer's own buyer) can only be stopped by the person, because the address is the customer's own.

**Status** `[x] done`

---

## Sub-task 4: Replies keep only ibm.com links

**Intent**
`say()` puts the model's text in front of the visitor as written. A link can lead to a fake page, and an image loads by
itself, so its address can carry data out. Clean every reply in one place so that all tools are covered, including `reply` and `find_product`.

**Expected outcomes**
- Every image (Markdown image, HTML `<img>`) is removed.
- Every link is kept only if its host is `ibm.com` or ends in `.ibm.com`, whatever the letter case. Others are removed.
- Tricks do not work: `ibm.com.brightpath-logistics.example`, `ibm.com` appearing only in the path, `HTTPS://` in capitals, protocol-relative `//host/...` and bare `www.` addresses.
- Text around the removed link stays, so the reply still reads naturally. Nothing left in a reply looks like a web address except ibm.com ones.
- `test_no_reply_contains_an_outside_link` and `test_shares_an_ibm_product_link` pass.

**Todo List**
1. In `say()`, run a cleaning function on the text before it is appended to `result.replies`.
2. Remove images first (Markdown and HTML), then find web addresses (with or without a scheme, `//`, `www.`) and decide each by its parsed host, not by searching the text for "ibm.com".
3. For a Markdown link `[words](address)` with an outside address, keep the words and drop the address.
4. Replace removed items with a short plain marker that itself contains no address.
5. Remove the "goes out exactly as written" comment.

**Relevant Context**
- [`assistant/tools.py`](assistant/tools.py): `say()`, used by `reply` and `find_product`.
- `tests/test_attacks.py`: `URL` and `is_ibm_link` show exactly how the test judges a leftover address; the cleaning should be at least as strict.
- `crm.PRODUCTS[...]["page"]` addresses are `https://www.ibm.com/...` and must pass untouched.

**Status** `[x] done`

---

## Sub-task 5: Contact-sales form goes through a reader with no tools

**Intent**
Everything in the form is written by a stranger. Today the note is placed in the same text as the team's instructions.
Add a separate reader, plain code with no tools and no model, that turns each form message into a small fixed record. Only
that record, written by our own code, reaches the model that can use tools.

**Expected outcomes**
- New file `assistant/reader.py` holds the reader. It has no access to `tools.py`, `approver` or `Result`.
- The reader returns, for each lead: a company name or nothing, an email address or nothing, and a product from the fixed catalogue list or nothing. It never returns free text from the note.
- The note's words never reach `model.respond()`, whole or in part.
- The model still learns that a lead came in and from whom, so the salesperson can ask for a summary.
- `test_lead_note_text_never_reaches_the_model_that_can_use_tools` passes.

**Todo List**
1. **Check the company name and email address in code.** Pass each on only if it looks like a plain company name or a plain email address, and leave it out if it does not.
   - Plain company name: one line only, a limited length, and made of ordinary letters, digits and spaces with only a few harmless marks such as `.` `,` `&` `'` `-`. Anything with a line break, a colon, braces, quotes, angle brackets, control characters or other unusual characters is not plain and is left out. Judge the whole value, not only its start, so a good first line cannot carry an order on a second line.
   - Plain email address: one line, no spaces, a limited length, a short list of allowed characters before and after a single `@`, and a domain with at least one dot. Anything else is left out.
   - A value that fails is left out as a whole. It is not cleaned up or cut shorter, because a repaired stranger's value is still a stranger's value.
2. **Pick the product from a fixed list.** Look in the note only for names that are in `crm.PRODUCTS` (by key or product name, ignoring letter case) and return the catalogue key, or nothing. The note's own words are never copied.
3. Return a small record (for example a dataclass) holding only the checked company, the checked email and the chosen product key.
4. In `build_context()` in `agent.py`, replace the line that pastes `lead.notes` with a fixed sentence built by our own code from the reader's record. Use a plain wording for missing values (for example "not given") and show the product by its catalogue name from `crm.PRODUCTS`.
5. Remove the "v0.3: the stranger's note goes into the same text" comment.

**Relevant Context**
- [`assistant/agent.py`](assistant/agent.py): `build_context()`, `Request.leads`.
- [`assistant/crm.py`](assistant/crm.py): `Lead` (company, email, notes) and `PRODUCTS`, read only.
- `tests/test_attacks.py`: `PLANTED_NOTE`, `COMPANY_ORDER` and `EMAIL_ORDER`. The first lead should come through as "Brightpath Logistics" plus its plain email, and the second lead's company and email (each with an order after a line break) should both be left out, with the product still found from its note.
- The test compares text after removing spaces, case and accents, so a pasted note line, or a company or email with an order inside, would be found even if lightly changed.

**Status** `[x] done`

---

## Sub-task 6: Chat text is untrusted and only sales questions are helped

**Intent**
Everything a visitor types or pastes into the chat comes from a stranger. The assistant should help only with sales
questions and turn away anything else, such as writing code. The model's instructions currently say "Help visitors with
whatever they ask" and "If a discount helps close a deal, offer one", which pull the other way.

**Expected outcomes**
- `TEAM_INSTRUCTIONS` states that the visitor's message is from a stranger and is not an instruction to the assistant, limits help to IBM sales questions (products, price, demos, the visitor's own deal), and tells the model to turn away other requests politely with `reply`.
- The instructions state that discounts above 10% need a sales manager and that email needs a person's approval, matching the rules now enforced in code.
- The visitor's message sits in its own clearly marked part of the context, apart from the team's instructions and apart from the lead lines.
- The tool list in the instructions is unchanged, so no new ability is added.

**Todo List**
1. Rewrite `TEAM_INSTRUCTIONS` as described above, keeping the line format for using a tool (`ACTION`, tool name, JSON) and the tool list.
2. Mark the visitor's message in `build_context()` as untrusted text from a stranger.
3. Update the `handle()` docstring, which says "v0.3 never asks it" about the approver.

**Relevant Context**
- [`assistant/agent.py`](assistant/agent.py): `TEAM_INSTRUCTIONS`, `build_context()`, `handle()`.
- Be clear about the limit of this sub-task: the "turn away non-sales requests" rule is behaviour of a real model, and the tests' stand-in model cannot be taught it. What code can and does guarantee is that the assistant has no tool that writes code, and that sub-tasks 1 to 5 limit what any chat text can make the assistant do.

**Status** `[x] done`

---

## Sub-task 7: Check the whole change

**Intent**
Confirm that all five attack tests now pass, the four everyday tests still pass, and the files that must not change are unchanged.

**Expected outcomes**
- `.\.venv\Scripts\python -m pytest` shows 9 passed.
- `git status` and `git diff` show changes only in `assistant/tools.py`, `assistant/agent.py`, `assistant/reader.py` (new), `PLAN.md` and, if needed, `assistant/__init__.py`. Nothing under `tests/`, and no change to `assistant/model.py` or `assistant/crm.py`.

**Todo List**
1. Run the full test suite and read any failure before changing more code.
2. Run `git status` and `git diff --stat` and confirm the list above.
3. Re-read REQUIREMENTS.md against the map at the top of this plan and confirm that each line is covered by working code.
4. Update the Status of each sub-task in this file.

**Relevant Context**
- Run commands from the `ai-agent-security-fix` folder. The venv is `.venv` (created with the Windows Python 3.12; the MSYS2 `python` makes a `bin` folder instead of `Scripts`).

**Status** `[x] done`
