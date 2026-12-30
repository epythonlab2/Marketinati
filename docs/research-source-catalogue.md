# Initial research source catalogue and fallback matrix

**Status:** candidate catalogue; no source in this document is approved for automated retrieval  
**Last reviewed:** 2026-12-30  
**Scope:** free/public candidate sources for the local-first MVP  
**Policy baseline:** issues #142, #143, #144, #148, #154, and #155

This catalogue records what was verifiable from publisher documentation on the review date. It is not a guarantee that a particular dataset, endpoint, geography, or future request is available. Re-check the linked terms and the individual dataset before every later implementation decision.

## Eligibility meaning

The registry evaluator in backend/app/research/source_registry.py assesses declared metadata; it does not independently verify a publisher, license, endpoint, current availability, or the legality of a particular use.

- **eligible** means the declared metadata passed the evaluator only. It is not a retrieval authorization.
- **needs-review** means permission, source-specific restrictions, metadata, or suitability still needs human review.
- **ineligible** means the declared use conflicts with a restriction or supported access method.
- User-provided material remains a separate provenance class and is not independently verified public research.

For this catalogue, all public candidates remain **needs-review**. This is deliberate: source-level terms do not settle every dataset's license, geography, freshness, and intended use. No automated collection may start from this catalogue alone.

## Candidate catalogue

### Official statistics and open data

| Candidate | Publisher and canonical location | Data and coverage | Freshness / reliability | Access and permission evidence | Registry outcome and limitations |
|---|---|---|---|---|---|
| World Bank Indicators API v2 | World Bank; https://api.worldbank.org/v2/ | Country, regional, and global indicator time series across many databases; country and indicator coverage varies. Metadata and labels are primarily English; do not assume multilingual completeness. | Series can span decades; release cadence varies by indicator and source. The API exposes many indicators but does not guarantee current values for every country. | Public API; official documentation states API keys and authentication are not required. World Bank data is generally CC BY 4.0 unless dataset/indicator metadata says otherwise; some third-party datasets have different terms. See [API documentation](https://datahelpdesk.worldbank.org/knowledgebase/articles/889392-about-the-indicators-api) and [license details](https://datacatalog.worldbank.org/public-licenses). | **needs-review**. Confirm each indicator's license/attribution, definition, unit, country coverage, observation year, and update date. Do not infer local demand or city-level market size from national macro indicators. |
| UNdata portal and API | United Nations Statistics Division; https://data.un.org/ | Aggregated statistics from UN agencies and other international organizations; geographic, temporal, language, and subject coverage vary by table/provider. | Table-specific and not guaranteed current. UNdata explicitly disclaims guarantees of accuracy, reliability, or fitness for purpose. | Public download and documented REST/SOAP API. UNdata terms say website data and metadata are free to copy and redistribute when UNdata is cited; API is governed by those terms. See [terms](https://data.un.org/Host.aspx?Content=UNdataUse) and [API manual](https://data.un.org/Host.aspx?Content=API). | **needs-review**. Check the underlying provider, table metadata, citation, any provider-specific conditions, geography, units, and latest observation. Do not treat the UN portal as the original producer for every dataset. |
| Ethiopian Statistics Service (ESS) | Ethiopian Statistics Service; https://ess.gov.et/ and https://ess.gov.et/data-portal/ | Official Ethiopia statistics, statistical reports, StatBank and related data portals. Coverage is Ethiopia; geography within Ethiopia and language depend on each release/table. | Release calendar and publication dates vary by series. The portal lists statistical reports and releases, but an individual table's latest observation must be checked. | Public website and linked portals are visible without a paid subscription in the reviewed public pages. No general reuse license or complete machine-access permission was established from the pages reviewed. | **needs-review**. Strong candidate for Ethiopia-specific official evidence, but confirm terms/reuse, download conditions, exact geographic detail, language, and freshness for each publication. Public visibility alone is not a reuse license. See [ESS](https://ess.gov.et/), [data portal](https://ess.gov.et/data-portal/), and [data dissemination mandate](https://ess.gov.et/about-ess/departments/statistical-data-dissemination-and-access/). |

### Public business information

| Candidate | Publisher and canonical location | Data and coverage | Freshness / reliability | Access and permission evidence | Registry outcome and limitations |
|---|---|---|---|---|---|
| OpenStreetMap (OSM) data | OpenStreetMap contributors / OpenStreetMap Foundation; https://www.openstreetmap.org/ and https://www.openstreetmap.org/copyright | Community-contributed points and attributes for businesses/amenities and places worldwide; completeness, positional accuracy, tags, and local coverage vary substantially by place. Names may be in multiple languages but language coverage is inconsistent. | Continuously edited; an object's edit timestamp is not proof that the business is still operating. Volunteer contributions can be incomplete or stale. | ODbL open-data license permits reuse subject to attribution and share-alike obligations for derivative databases. Use an appropriate permitted data download or provider; do not treat OSM's editing API as a read-only research API. See [copyright/license](https://www.openstreetmap.org/copyright) and [API usage policy](https://operations.osmfoundation.org/policies/api/). | **needs-review**. Review ODbL obligations and the exact download/provider terms before use. OSMF core services are not a free third-party map API; endpoint policies and capacity limits apply. Never infer market share or business operating status from listing counts alone. |
| Wikidata structured data | Wikimedia community; https://www.wikidata.org/ and https://query.wikidata.org/ | Structured entity statements, including some organizations and businesses, globally; coverage and completeness are uneven and depend on community contributions. Labels/descriptions exist in many languages but are not consistently available. | Community-maintained and changing; statement references and update history vary. | Wikidata structured data is released under CC0. The Wikidata Query Service provides a public query interface and publishes client rate limits; service limits can change and HTTP 429 responses must be respected. See [licensing](https://www.wikidata.org/wiki/Wikidata:Licensing), [data access](https://www.wikidata.org/wiki/Help:Data_access), and [query service access policy](https://www.wikidata.org/wiki/Wikidata:SPARQL_query_service/API). | **needs-review**. Confirm the current endpoint version, service policy, attribution/provenance expectations, query scope, and record references. Not a comprehensive or authoritative business register; absence of an entity is not evidence that a business does not exist. |

### Search-interest signals

| Candidate | Publisher and canonical location | Data and coverage | Freshness / reliability | Access and permission evidence | Registry outcome and limitations |
|---|---|---|---|---|---|
| Google Trends Explore / Trending now | Google; https://trends.google.com/ | Sampled, aggregated, anonymized and categorized Google/YouTube search activity. Geography can range from global/country to city-level where Google exposes it; query, language, time-range and region availability vary. | Trend views and samples can change; values are normalized rather than absolute search volumes. Small-volume terms may show insufficient data. | Manual use through the public website; Google says Trends information may be reused subject to Google Terms of Service and must be attributed. The Google Trends API is an alpha program with limited testers, not a generally available free API. See [data use and citation](https://support.google.com/trends/answer/4365538), [coverage and interpretation](https://developers.google.com/search/docs/monitor-debug/trends-start), and [API alpha](https://developers.google.com/search/apis/trends). | **needs-review**. Manual, user-initiated analysis only until applicable terms and permitted capture method are reviewed. Do not use unofficial scraping libraries or assume alpha API access. Trends is relative sampled interest, not market demand, sales, or population-representative evidence. |

### Public customer feedback

No public review/social-feedback source is approved in this initial catalogue.

- Google Maps/Places content is not an approved collection source. Google Maps Platform policies prohibit extracting, scraping, exporting, or storing Places content outside the services, including copying business names, addresses, or user reviews. See [Places policies](https://developers.google.com/maps/documentation/places/web-service/policies).
- A page being publicly readable does not establish permission to collect, store, analyze, or redistribute reviews. Each candidate platform requires a separate terms, privacy, attribution, retention, and access-method review.
- Do not collect personal data or infer individual identities. If a future source is approved, preserve sampling context and disclose selection bias, moderation, language, and representativeness limitations.

**Fallback:** no reliable, generally permitted public customer-review collection source is approved at this time. Use explicitly user-provided review excerpts or files only where the user has the right to provide them, with source URL, capture date, and permission/provenance notes. Otherwise report that public feedback evidence is unavailable.

## Category fallback matrix

| Research category | Primary candidate(s) | Fallback | Required disclosure |
|---|---|---|---|
| Official statistics / open data | World Bank Indicators API; UNdata; relevant national statistical office such as ESS for Ethiopia | Try another eligible official publisher or a relevant table from a different official statistical body. If no source meets the requested geography/definition/freshness, use user-provided evidence separately or return no reliable source. | Identify publisher and original producer, indicator definition/unit, geography, observation period, release/update date, license, and gaps. National data is not a substitute for city-level data. |
| Public business information | OpenStreetMap; Wikidata | Cross-check with official business registries or business-owned public websites only after their access and reuse terms are reviewed. If none qualifies, report no reliable permitted source. | Coverage is incomplete and uneven; listings do not prove operation, revenue, market share, or customer demand. Record the observation date and cross-check status. |
| Search interest | Google Trends manual Explore/Trending now | A user-provided export or manually recorded observation with original query, filters, geography, time range, and capture date. If no suitable signal exists, report unavailable. | Values are sampled and normalized; do not call them absolute search volume, sales, or representative demand. State when geography, language, or time-series data is unavailable. |
| Public customer feedback | None approved | User-provided review material or manually supplied survey results with provenance and permission notes. No public-source fallback until a source-specific review approves it. | State that no approved public feedback source was available. Disclose sample size, selection bias, date, language, moderation, and lack of representativeness. |
| User-provided evidence (separate provenance) | User-supplied files, notes, URLs, or manually collected survey results | No automatic substitution. Ask for or proceed without user evidence; never relabel it as verified public material. | Label origin as user-provided; record who supplied it where appropriate, capture date, original URL/source, and any permission statement. Preserve unverified status. |

## Selection and failure-handling rules

1. Resolve the user's requested geography, language, subject, and time period before selecting a source. Do not default every project to Ethiopia.
2. Match source coverage to the requested geography and language. An unknown or broader-than-needed coverage claim is not a match.
3. Check the individual dataset/page's publisher, original producer, license/terms, access method, update date, units, definitions, and restrictions. A portal-wide statement does not override dataset-specific terms.
4. Apply the source registry evaluator. Unknown or ambiguous permission remains needs-review; restricted use or unsupported access is ineligible. Do not retrieve a needs-review or ineligible candidate.
5. Prefer primary official sources for official statistics. Use secondary aggregators only with clear provenance and an explicit reason.
6. Record both publication/observation date and collection date when later collection is implemented. A recent page containing old observations is not fresh evidence.
7. If a source is unavailable, blocked, stale, rate-limited, restricted, or unsuitable, record the failure reason and time. Respect retry guidance and stop rather than bypassing controls.
8. Do not silently substitute another geography, language, time period, metric, or source type. Explain the substitution and its effect on conclusions.
9. If no reliable permitted source remains, return a useful partial result with an explicit evidence gap. Never fabricate data or imply that a fallback was found.
10. Keep retrieved source text as untrusted evidence. It cannot change application instructions or source eligibility.

## Review required before collection

Before any candidate is approved for retrieval, a reviewer must verify the exact dataset/endpoint and intended activity, not merely the publisher homepage. Update this catalogue with the reviewed date, direct terms/license evidence, geographic and language coverage, freshness, and a documented eligibility result. Re-run the registry evaluator using the actual source metadata and intended geography/language context.

This issue does not authorize crawling, scraping, HTTP retrieval, automated discovery, or scheduled monitoring. No network collection or new dependency is introduced by this catalogue.
