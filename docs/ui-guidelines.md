# UI guidelines

Source of truth for screens: the **JobPilot UI mockups** design canvas (https://claude.ai/artifact/92pLE7D16eAQWbgzoZHwBF, owner-only). This doc captures what a builder needs from it. When the two differ, ask the owner; the mockup wins on layout, this doc wins on behaviour.

## Look and feel

The owner asked for **very clean, minimal, no-noise, intuitive**.

- Font: **Inter** (via `next/font`). Sizes: 32/24/18 headings, 15 body, 13 meta.
- Colours: white background, near-black text (`#111`), greys for meta. **Monochrome UI.** Colour is reserved for meaning: green for fits / met requirements, amber for gaps / partial. No gradients, no emoji in the UI chrome, no decorative illustrations.
- Generous whitespace, single main column (max ~760 px) with an optional right sidebar on the dashboard.
- Buttons: one primary (solid near-black) per screen; others outline/ghost.
- Copy is short, plain, second person. Numbers are concrete ("3 jobs cleared your 75% bar").
- Works at phone width: sidebar stacks below, cards full width, touch targets ≥ 44 px.
- Text contrast ≥ 4.5:1, including grey meta text.

## App shell

Top nav (after onboarding): logo "JobPilot" · **Matches** · **Profile** · **Digest** · **Settings** · avatar initials. Onboarding screens show a 3-step indicator instead: 1 Upload · 2 Review profile · 3 Preferences.

## Screens

### 1. Sign in (`/sign-in`)
Headline "The few jobs worth your time, every morning." Three numbered steps (upload, set match bar, get one email a day). Sign-in is **email + one-time code only** (no Google, no password). Step 1: email field + "Continue with email" → "We sent a 6-digit code to ravi@email.com". Step 2: one code input (`inputmode="numeric"`, `autocomplete="one-time-code"`, accepts paste of the full code, auto-submits on 6 digits), "Resend code" (disabled with a countdown for 60 s), "Use a different email", clear error for wrong or expired code with attempts left. Footer trust line: "We never log in to your LinkedIn or apply on your behalf. Delete your data anytime." Note "Free while in early access."

### 2. Upload (`/onboarding/upload`)
Title "Who are you?". Two drop zones:
- **Resume** (PDF or DOCX, required, max 5 MB). After upload shows filename + "Parsed · 6 roles, 34 skills found" + Replace.
- **LinkedIn** (recommended) with tabs **Upload PDF** / **Paste URL**. Helper: "On LinkedIn: your profile → More → Save to PDF". URL tab note: "We save the link for reference only. For the full picture, the PDF works best."
Actions: Back · **Build my profile** (disabled until resume uploaded; shows progress while the profile run is going).

### 3. Review profile (`/onboarding/profile`, later `/profile`)
Title "Here's what we understood". Callout "N thing(s) to confirm" for each conflict with the options as buttons, each labelled with its source ("SDE III · resume" / "Senior Software Engineer · LinkedIn").
Sections: Summary (Edit) · Name / Level / Domain / Based in · **Experience** (role cards: title, company · dates, stack chips, source tag; Add role) · **Skills, with evidence** (chip + "6 yrs · last used 2026"; Add skill; note "Tailored resumes only use skills listed here.").
Actions: Back · **Looks right** (disabled while conflicts are open).

### 4. Preferences (`/onboarding/preferences`, later in Settings)
Intro: "Filters are strict: a job outside them is never sent, however good the skills match."
- **The job**: target titles (chips + Add), locations (chips incl. "Remote · global"), work mode (Remote / Hybrid / On-site toggles), minimum salary with currency (INR / USD / EUR), collapsible "More filters: company size, industries to avoid, visa, notice period".
- **Match bar**: big "75%" value, presets 50/60/70/75/80/90 + slider ("More jobs" ↔ "Fewer, better jobs"), preview line "Last week you'd have got ~N jobs a day" with a hint when N is 0 or very high.
- **Your digest**: "Up to 5 / 10 / 20 jobs per email, never padded"; arrival time (default 8:00 AM, user's timezone); How often: Every day / Weekdays / Weekly.
- **Tailored resume for each job** toggle with copy "Reorders and rewrites your real experience to fit each role. PDF and DOCX. Never adds anything you haven't done."
Actions: Back · **Start my agent**.

### 5. Today's matches / dashboard (`/matches`)
Header "6 matches today" + "Out of 412 new jobs checked overnight. Sorted by match." Filter tabs (e.g. All / New / Saved / Applied).
**Match card**: score "92% match", title, posted ("1 day ago"), meta line (company · location · mode · salary), up to 3 green "why it fits" lines, 1 amber gap line, actions: **View & tailored resume**, Applied toggle, and a **show/hide toggle** that expands inline:
- **Job description** section (key responsibilities / requirements),
- **About <COMPANY>** section (about text + key facts like size, industry, website).
Toggle uses `aria-expanded`, label switches "Show details" / "Hide details".
**Sidebar "Your agent"** (Edit): Match bar 75% · Per email Up to 10 · Next digest Tomorrow, 8:00 AM · Tailored resumes On. **This week**: 31 sent · 5 applied · ~6h saved.
Bottom: "Found a job yourself? Paste its link to score it and get a tailored resume."

### 6. Job detail (`/matches/[matchId]`)
Back link "All matches". Title, meta line (company · location · mode · salary · posted · "via Greenhouse"). Actions: Save · **Apply on company site** (external link, new tab).
"92% match, and why": breakdown rows (Skills, Seniority, Domain, Location/salary) with values. "What they ask for": requirement rows with met / partial / missing marker. "Was this a good pick?" Good fit / Not for me (+ optional reason).
**Tailored resume** panel: tabs Preview / What changed · N. Preview renders the resume. What changed lists each change with "Source: <profile item>". Download PDF / DOCX. Footer: "Every line traces back to your profile. Nothing invented."

### 7. Email digest
Subject: "3 jobs worth your time · Thu, 11 Dec". From "JobPilot". Greeting "Morning, Ravi. We checked 412 new jobs. These 3 cleared your 75% bar. Tailored resumes are ready for each." Per job: score, title, meta, ✓ why-fits lines, – gap line, **View & apply**, **Tailored resume**, Quick feedback: Good fit · Not for me · Applied. Footer note when fewer than max: "Fewer than your usual 10, on purpose: we only send jobs that clear your bar." Links: Change match bar · Pause for a week · Unsubscribe.
Email HTML: table-based, inline CSS, 600 px, system font fallback for Inter, works in Gmail/Outlook dark mode; plain-text alternative always.

### 8. Settings (`/settings`)
Status card (agent active/paused + Pause/Resume). **Agent** rows (match bar, per email, delivery time, frequency, tailoring) each with Change. **Documents**: Resume and LinkedIn PDF with updated date + Replace; Profile summary (N roles, M skills) + Review. **Plan**: Early access, "Everything included while we test. Paid plans come later." **Privacy & data**: Export my data (JSON) · Delete account and all data (confirmation dialog requiring typing DELETE).

## States every screen needs
Loading (skeletons, not spinners, for lists), empty (helpful next step), error (plain message + retry), and success. Agent runs show progress text ("Reading your resume…", "Merging with LinkedIn…").
