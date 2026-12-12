# Product
<!-- impeccable:product-schema 1 -->

## Platform
web

## Users
Procurement and logistics staff at Acme Corporation's Hamburg pump plant (fictional hackathon customer):
- **Felix Brunner, Senior Buyer (Electronics).** Spends about two hours every morning cross-checking SAP, his inbox and the weekly plan, and about 30 minutes per changed order confirmation. Wants a changed date or quantity flagged and a chase mail prepared; approves anything sent in his name.
- **Raj Patel, Logistics Planner.** Spends about 90 minutes a day chasing ETAs across three carrier portals into a hand-kept tracker. Owns line risk. Wants carrier status pulled and real part risk flagged; keeps the final button on any booking. Refuses a new portal or a long daily email.
- **Clara Weiss, Quality & Compliance.** Chases releases, concessions and certificates across a spreadsheet, folders and email; audit in about 95 days. Wants expiry warnings, drawing-revision checks and prepared decisions; a person signs every release or concession.
- Secondary: Dr. Maren Vogt (Head of Procurement) wants exceptions with options and a recommendation and approves spend; Nils Berger (IT) reviews anything that changes SAP or sends mail in Acme's name.
- Evaluators: hackathon judges watching the pitch video (business case, technical depth, taste, working product).

## Product Purpose
Keep the assembly line running. The product finds the part that will run short, on which day and by how much, from Acme's own sources; prepares the action that prevents it (a supplier chase, a status decision, a correction); and changes the forecast only after a person reviews the evidence and approves. Success: the planner sees the risk before the Friday shortage, acts in one place, and can defend every number.

## Positioning
Every number is a claim with proof. Agents read SAP exports, the logistics tracker, the weekly plan, order confirmations, delivery-note scans, contracts and supplier emails in five languages, turn them into claims (who promised what, how many, by when), and put disagreeing claims side by side. Clicking any claim shows the exact spot in the original source. The agent prepares; a person presses the button, with a reason kept in the history.

## Operating Context
- Sources: SAP purchase orders, goods receipts, stock and shipment exports; logistics tracker spreadsheet; weekly plan workbook; supplier order confirmations (PDF), contracts, notices; receiving scans (JPG/PNG); supplier email replies.
- Workflow per case: see the shortage → ask the supplier (draft) → approve and send the exact email → read the reply → review before/after → accept or reject the forecast change. Conflicts between sources are decided by choosing a claim with a reason.
- Data refreshes every few hours; sources disagree and contain gaps by design.
- One plant (PLT-HAM), one planning week at a time (W51: 14–18 Dec 2026), Monday–Friday, two shifts, 06:00 cutoff.

## Capabilities and Constraints
- Built: FastAPI backend with a deterministic Shortage Radar, approval-gated Gmail send and reply reading through the Google Workspace MCP server, OpenAI drafting and reply extraction (gated), SQLite with an audit history; React/TypeScript/Vite frontend.
- Modes must stay labelled: fixture (read-only), replay (simulated emails and replies), live.
- Approve & send is the single gate before any email leaves; nothing changes the forecast without a separate review.
- Acme data stays local and is for the hackathon only; demo data in shared files is synthetic.
- Terminology from Acme's world: order confirmation, promised, confirmed, dock, pick-up, block, concession, PO line, shipment.
- Brand: **Keel** ("Keep every part above zero", documented in `docs/notes/BRAND.md` and `design/brand/`); "Shortage Radar" is the core forecasting module; team name 2KO. Undecided: business model details (per plant per month, priced against the cost of a line stop, is the working hypothesis).

## Brand Commitments
- Visual direction (chosen 12 Dec 2026 by Karim E): the category standard, a clean operations app (left sidebar, white panels, one blue primary, red only for short), executed at full craft. Quality bar: Stripe Dashboard.
- Chosen component shapes are recorded in `design/options/CHOICES.md`.

## Evidence on Hand
- Acme round-one interviews with all five staff, word for word: `Karim/clients/` and `Karim/clients/INSIGHTS.md`.
- Real W51 cases: carton shortage CMP-ECP-009 (5,600 short Friday 18 Dec if PO 4500318981's 20,000 slip), ProRotor shipment SHP-2026-04234 status conflict, PO 4500318980 later OC date, 8,000 vs 80,000 receiving scan, Pune failed lot, Dongguan rev C impeller.
- No customers, testimonials, pricing or benchmarks exist; do not invent them.

## Product Principles
1. Agents prepare, people press the button; every decision keeps who, when and why.
2. Every number carries its source, highlighted in the original.
3. Show where the sources disagree before showing a conclusion.
4. Meet each role at their own last step on one shared core of claims, evidence and history.
5. Say it in Acme's words, with the day and the quantity first.

## Accessibility & Inclusion
Keyboard-first use for long daily sessions (Felix's two hours); visible focus; status never conveyed by colour alone; readable in dark mode and at 390 px width; respects reduced motion.
