# Virginia Legislative Tracker

A daily, independent research dashboard for Virginia General Assembly bills and resolutions. Official legislative information comes from the Virginia Legislative Information System ([LIS data files](https://lis.virginia.gov/data-files)). The repository and dashboard contain public legislative facts and independent research classifications; no private advocacy records or organizational approvals.

## What it does

- Ingests the full 2027 Regular Session (LIS session code 20271) bill inventory, summaries, sponsors, standing committees, committee rosters, subcommittee names and rosters, docket/subdocket entries, bill history, text-version designations, and amendment document identifiers.
- Joins identifiers across feeds, including zero-padded bill numbers. Shows chief, co-, and other patrons using the LIS patron roles.
- Separates a **last recorded standing-committee referral**, a **historical assignment to a subcommittee**, and a **docket appearance**. An absent docket feed means unavailable data, not that no hearings are scheduled.
- Compares successive snapshots. New amendment IDs, version identifiers, or changed summaries trigger a text/summary/amendment change flag; action/sponsor/docket changes are tracked separately. The first run establishes a baseline.
- Screens all records against five detailed, editable policy rubrics: large-load financial safeguards, additional clean procurement and flexible demand; PBR structural ratemaking and incentives; EV charging/accessibility and managed charging; healthy forests and climate-smart siting; and interconnection modernization including IREC/IEEE standards, export-based reviews, equipment/fee limits, approval deadlines and storage tariffs. The independent rubric is paraphrased from the substantive Virginia December policy submissions; no correspondence, internal approvals, or organizational position is published.
- Provides filtering, policy area scores, evidence excerpts, sponsor names, committee and subcommittee memberships, bill details and complete available legislative history. Official LIS links are maintained.
- Produces a transformed bill-index CSV, a structured JSON file, and a queryable SQLite database, without republishing original LIS CSV files.

## Running the tracker

From the repository:

```sh
python -m unittest discover -s tests -v
python tracker.py --session 20271
python -m http.server 8000 --directory dist
```

Open http://localhost:8000. Alternatively open `dist/index.html` directly from the downloaded dashboard artifact.

### Daily refresh

The **Daily legislative refresh** GitHub Actions workflow runs each morning at 7:15 Eastern, as well as on manual request and code changes to the tracker. It updates the public, derived snapshot `state/current.json`, including the cumulative change log; it saves a downloadable dashboard artifact and a separate SQLite artifact. The workflow refuses to overwrite the last successful snapshot if a required input fails, the bill inventory is invalid, or its row count unexpectedly falls by over 25%. Missing pre-session docket files are recorded explicitly. Review the Actions run log for issues.

Open the repository's **Actions → Daily legislative refresh** and download:

- **legislative-dashboard**: interactive website files plus JSON and CSV export. Extract the ZIP and open `index.html`.
- **legislative-backend**: SQLite database, suitable for DB Browser for SQLite, Python, or a SQL client. For example:

```sql
SELECT b.id, b.title, b.chief_patron, s.topic, s.score, s.direction
FROM bills b JOIN scores s ON s.bill_id=b.id
WHERE s.topic='interconnection'
ORDER BY s.score DESC, b.id;
```

The source snapshot remains in `state/current.json` and Git history. The Actions artifacts retain the dashboard for 14 days and SQL database for 30 days. GitHub schedules can be delayed; on public repositories schedule workflows may be disabled after prolonged repository inactivity. See [GitHub Actions schedule documentation](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule).

### Public dashboard — recommended initial hosting: GitHub Pages

The dashboard is a lightweight read-only web application; no expensive always-on server is needed.

1. In repository **Settings → Pages**, choose **GitHub Actions** as the source.
2. In **Settings → Secrets and variables → Actions → Variables**, add repository variable `PUBLISH_PAGES` with value `true`.
3. Run the daily refresh workflow once from Actions. The Pages deployment job publishes the data and website. Future daily runs update both.

The underlying structured JSON and derived CSV can be downloaded from the dashboard; SQL access is through the repository's database artifact. There are no private organizational decisions or credentials in the published data.

### AWS hosting — optional, not yet provisioned

For greater control of hosting or a future authenticated API, the optional `infra/aws-static-site.yml` CloudFormation template creates a public HTTPS CloudFront distribution with a private S3 origin and a scoped GitHub deployment role. It requires an existing GitHub Actions OIDC provider in the AWS account. The owner must review AWS charges, set up the provider and deploy the stack; no AWS resources are created by the default workflow.

Set repository Actions variables `PUBLISH_AWS=true`, `AWS_REGION`, `AWS_ROLE_ARN`, `AWS_BUCKET`, and `AWS_DISTRIBUTION_ID` using the stack outputs. The daily workflow then syncs only the static dashboard and public transformed data to S3 and invalidates CloudFront. No persistent AWS access keys are needed. [OIDC guidance](https://docs.github.com/en/actions/how-tos/secure-your-work/security-harden-deployments/oidc-in-aws). The role is restricted to the repository's main branch. Never publish private approvals, email, or credentials in `dist/`.

## Full-text ingestion and scoring

LIS is the authoritative source for inventory, document IDs, amendments, history, sponsors, and committees. LIS restricts API access to personal use; the public dashboard does not use that API. Full bill and amendment text comes from the licensed **[LegiScan Public API](https://legiscan.com/legiscan)** ([CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)). The API offers a free account and 10,000 requests/month. Register for a key and save it directly as an Actions repository secret named `LEGISCAN_API_KEY`. Never commit or paste keys in issues. No account or billed services are created by the workflow.

The tracker requests the exact Virginia regular-session master list, compares change hashes and caches public bill metadata and extracted documents across runs. It accepts a document as verified only when the provider's official state link matches the LIS bill and document identifiers for the session (prior-year link also permissible for a flagged carryover). Ambiguous versions, unsupported/scanned documents and missing amendments remain unverified. HTML and text are extracted in full, preserving explicit deletion/insertion markup; PDF extraction uses `pdftotext` and cannot always preserve legislative markup or scanned pages. No silent substitution of a summary for verified text.

By default the daily budget is at most 250 LegiScan API requests per run, with a persisted 9,000 monthly ceiling; repeated interruptions can spend requests without updating the persisted counter. The provider's quota remains authoritative. Initial backfill happens in batches, prioritizing noncarryover and high preliminary-relevance records. New/amended texts are fetched when identified; paid AI is not needed to retrieve full text. The document cache is kept in GitHub's Actions cache, not deployed or committed. The dashboard reports exact retrieval and review coverage. A missing provider document is not proof that LIS has none.

### Policy scoring

The five policy area tabs are multi-label, not mutually exclusive. Relevance indicates strength of a policy relationship even when a bill opposes the objectives. The all-policy list and policy tabs can surface relevant separately assessed proposed amendments as well as current bill text; the displayed document is identified explicitly. The default view excludes records reported failed by LIS; all statuses are selectable, and carryover flags are retained separately.

### Opposition watchlist

A separate, threshold-independent **Opposition watchlist** shows explicit, version-scoped independent opposition and automated rollback leads. The first confirmed entry is the introduced 2027 SB852 (prefiled November 9, 2026), for its RGGI suspension and repeal provisions. A later text version requires re-review. Rules flag explicit RGGI withdrawal/suspension, renewable portfolio standard repeal, and certain clear clean-energy mandate repeals; semantic assessments indicating material opposition to a tracked policy are also candidates when enabled. No party, patron, mere topic mention, or absence of a lead determines a position. Existing law, deleted language and amendment context may affect interpretation; automated matches remain **Review required**. Full-text and proposed-amendment findings are used when the exact documents are available; title/summary leads are separately identified. This screen is intentionally narrow; absence of a flag is not a clearance or endorsement. The independent watchlist is not an organizational advocacy approval.

The watchlist is visible in the dashboard, the CSV and JSON export, and the `opposition_watchlist` SQLite table. New opposition candidates are prioritized for full-text retrieval. The default status filter continues to exclude failed bills; change it to see historical records.

### Review methods

- **Summary fallback**: keyword triage against title and available summary; clearly labeled as unreviewed full text.
- **Full-text mechanism screen**: examines every extracted passage for candidate objective mechanisms near a topic anchor. A narrow mechanism can rank as highly as a comprehensive proposal. The weighted candidate leads are not confirmed scope, direction, or coverage. Direction and alignment remain unassessed.
- **Semantic full-text assessment** (optional paid): evaluates each of the 36 weighted policy objectives against the complete retrieved document. Relevance is the strongest objective relationship (0–4 × 25); materially addressed objectives have relevance ≥3. Signed alignment (-100 to +100) is the weighted mean of alignment ratings among materially addressed objectives only. Unaddressed objectives do not reduce alignment; any unresolved material objective leaves the aggregate alignment unscored. Coverage (0–100%) is the sum of the weights materially addressed, regardless of support or opposition. Confidence is the lowest evidence rating among material objectives, on an ordinal 0–100 scale. A narrow bill can score +100 alignment and 14% coverage. A study may fully align with an objective requesting a substantive study; a vague study cannot fully satisfy an implementation objective. The model must cite numbered passages in the complete normalized source; the program resolves those IDs to exact supporting excerpts, validates their presence, and publishes only source text. A valid passage ID does not prove the interpretation is correct; human review remains essential. Oversized documents or rejected/failed model responses retain the provisional screen. Amendments are separate and never assumed adopted; missing base context can make alignment uncertain.
- **Weights and provenance:** Policy objectives are independent paraphrases of December Virginia policy materials and detailed policy work, including the December 5 SCC PBR comments. The initial weights are analytical judgments and editable in the version-controlled rubric, not formal endorsements. No unpublished drafts, correspondence or organizational approval discussions are published.

### Activating daily AI review

The workflow automatically starts paid full-text review when the repository has the Actions secret `OPENAI_API_KEY`. The default model is pinned to `gpt-5.4-mini-2026-03-17` and the temporary calibration allowance is 30 attempts per Eastern calendar day and 200 per month (including failed API calls); reduce the daily allowance to 12 after the initial backlog and validation are cleared. Create a dedicated OpenAI API project/key with API billing enabled, store it only in GitHub Actions Secrets, and never paste the key into a public file or issue. The API is billed separately from ChatGPT. The optional Actions variables `OPENAI_MODEL`, `SEMANTIC_LIMIT` and `SEMANTIC_MONTH_LIMIT` override these defaults; set either limit to 0 to pause spending. The CLI default remains 0 for local runs.

Only verified public legislative text and the paraphrased rubric are sent, not source emails or unpublished drafts. Bills and separate amendments with candidate mechanisms, subject anchors or opposition leads are prioritized; failed bills and unanchored texts remain rules-screened. The model is asked to assess the entire document as ordered source passages, with a 160,000-character input-text limit and 6,500 completion-token limit including reasoning. Oversized or incomplete responses remain provisional. The stored daily and monthly counters use successful published snapshots, so they are operational request controls, not a guaranteed dollar or provider-side hard spending limit (a failed workflow before snapshot persistence can lose its counters). Configure independent project billing controls if desired. Token counts reported in the job summary are for valid assessments, not a billing statement.

Missing credentials, API permission or quota errors, and an exhausted allowance do not stop the public LIS refresh. Unchanged assessed documents are cached by exact document ID and text fingerprint, rubric, and pinned model—even after temporarily pausing AI review. Only eligible pending documents receive paid requests. The dashboard's Data & methodology view reports review status, model and usage, and the bill explorer labels each substantive assessment separately. Always inspect evidence and the official bill text before relying on an assessment.

The SQL artifact adds `text_reviews`, `amendment_scores`, and `objective_scores` tables; the public JSON and CSV include review provenance and alignment where assessed. The source rubric is versioned in `rubric.json`, and the dashboard explains the individual mechanisms.

## Data access and controls

Source columns by feed are enumerated in `tracker.py` and verified at ingestion. Each bill has a stable session plus bill ID, a digest of its available version/summary/amendment metadata, a separate legislative activity digest, and source-specific provenance. For docket rows and subcommittee history, no unreported schedule is inferred. Committee rosters are from the session file, not a historical roll-call roster.

The SQLite backend supports `opposition_watchlist`, `text_reviews`, `amendment_scores`, `bills`, `sponsors`, `committees`, `subcommittees`, `bill_committees`, `assignments`, `dockets`, `versions`, `amendments`, `history`, `scores`, `changes`, and `feeds`.

Public information only. Any individual advocacy approval workflow, reviewer notes, stance or messaging must be stored separately in an access-controlled system, keyed to the exact bill text version. This project is independent research, not an endorsement or authorization to advocate.

