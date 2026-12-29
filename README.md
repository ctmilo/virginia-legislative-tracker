# Virginia Legislative Tracker

A daily, independent research dashboard for Virginia General Assembly bills and resolutions. Official legislative information comes from the Virginia Legislative Information System ([LIS data files](https://lis.virginia.gov/data-files)). The repository and dashboard contain public legislative facts only; no private advocacy records or organizational approvals.

## What it does

- Ingests the full 2027 Regular Session (LIS session code 20271) bill inventory, summaries, sponsors, standing committees, committee rosters, subcommittee names and rosters, docket/subdocket entries, bill history, text-version designations, and amendment document identifiers.
- Joins identifiers across feeds, including zero-padded bill numbers. Shows chief, co-, and other patrons using the LIS patron roles.
- Separates a **last recorded standing-committee referral**, a **historical assignment to a subcommittee**, and a **docket appearance**. An absent docket feed means unavailable data, not that no hearings are scheduled.
- Compares successive snapshots. New amendment IDs, version identifiers, or changed summaries trigger a text/summary/amendment change flag; action/sponsor/docket changes are tracked separately. The first run establishes a baseline.
- Screens all records against five transparent, editable policy categories: large loads and data centers; utility regulatory incentives and grid efficiency; transportation electrification; forests and land use; interconnection modernization.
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

## Scoring

Default scoring is a no-cost, deterministic keyword relevance screen across **all** bills and all five topical areas. It is deliberately labeled provisional. A strong phrase contributes a base 40 points plus up to 45 points for multiple strong matches; related phrases add up to 25 points (capped at 100), whereas related-only matches are capped at 35. Relevant excerpts are taken from the title and available summary. This is neither an alignment probability nor a conclusion that a bill advances the policy; direction defaults to unclear. Adjust the topic terms in `rubric.json`.

To enable evidence-based semantic scoring, set the repository secret `OPENAI_API_KEY`, repository variable `OPENAI_MODEL` to a JSON-capable model authorized for that API account, and variable `SEMANTIC_LIMIT` to the maximum number of paid bill assessments per daily run. Default is 0; estimate and approve API costs before enabling. The model receives only public title and LIS summary text, evaluates four dimensions (mechanism 40%, objectives 30%, scope 20%, specificity 10%), classifies direction separately, and returns evidence. Evidence must occur in the supplied title or summary. Invalid output falls back to the provisional method. Previously assessed unchanged version/summary/rubric/model combinations are reused. If newly eligible bills exceed the cap, the highest provisional relevance scores are assessed first, and others retain provisional scores. All rows remain visible even without a model assessment.

Do not treat a summary of a bill as a perfect match to its current operative text. LIS publishes amendment identifiers and versions; the current edition is available through the bill detail link. This version tracks amendment document IDs and associated history, but does not retrieve or semantically compare full amendment text, and the summary may lag a substitute. Review the exact bill and amendment text before any decision. A future authorized LIS API integration can add this capability. The LIS API is restricted to personal use per the [official documentation](https://help.lis.virginia.gov/data/index.asp); the public tracker currently uses the permitted CSV data.

## Data access and controls

Source columns by feed are enumerated in `tracker.py` and verified at ingestion. Each bill has a stable session plus bill ID, a digest of its available version/summary/amendment metadata, a separate legislative activity digest, and source-specific provenance. For docket rows and subcommittee history, no unreported schedule is inferred. Committee rosters are from the session file, not a historical roll-call roster.

The SQLite backend supports `bills`, `sponsors`, `committees`, `subcommittees`, `bill_committees`, `assignments`, `dockets`, `versions`, `amendments`, `history`, `scores`, `changes`, and `feeds`.

Public information only. Any individual advocacy approval workflow, reviewer notes, stance or messaging must be stored separately in an access-controlled system, keyed to the exact bill text version. This project is independent research, not an endorsement or authorization to advocate.
