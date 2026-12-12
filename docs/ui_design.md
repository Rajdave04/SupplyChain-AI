# Streamlit UX specification

Professional enterprise command center, dark navy background #0B1120, surfaces #1E293B, primary blue #3B82F6, green #10B981, amber #F59E0B, red #EF4444. Use readable contrast, system/Inter if available, consistent typography and spacing; no gratuitous gradients or emojis, minimal CSS. Native Streamlit components first; no React/Node. Responsive wide layout; avoid fixed widths and inaccessible controls.

## Navigation
Intelligence: Overview, AI Assistant. Operations: Transportation, Warehouse & Inventory, Cargo Monitoring, Driver Safety, Supplier & Demand, Delivery Performance, Risk & Disruptions, Cost Analysis, Port & Customs. Administration: Knowledge Base (admin actions only), Reports, Security & Audit Logs (admin), Settings/session. Group related modules if needed to keep code compact. Auth gate at entry; backend independently enforces access. Sign out clears token and local state.

## Dashboard
Header with historical date range and filters (date, risk classification; reset). Four KPI cards: observations, high-risk observations, mean delay probability, mean fulfillment score (not fulfillment rate). Plotly time trends grouped by date, risk distribution and operational indicators; chart labels/units verified. Use module-specific charts as defined in features.md, sortable paginated table, download permitted filtered rows. GPS point map using PyDeck, not vehicle movement paths; sample/cluster large datasets and label it. Never use fake counts or unknown currency symbols. Data/empty/loading/error states; clearly distinguish live weather from historical records.

## Assistant
Chat history, new conversation, suggested queries, input box, streaming progress. Show observable tool status, elapsed time and optional sanitized SQL/tool result expanders; do not display private chain of thought. Show source chips or text citations (SOP version/section, database filters/counts, weather date/location), evidence table, warnings and suggested next steps. Reports downloadable only after generation. No buttons with no implementation. Session isolation and persisted history on refresh; no hidden user IDs used as authorization.

## Knowledge base and audit
Admin upload Markdown/TXT/text PDF, validation errors, hash duplicate detection, indexed status, metadata, preview/retrieval test and explicit authorized removal; do not auto-ingest reference PDFs. Audit filters by date/status/tool/session, sanitized payload and duration, no credentials; paginated. Reports list only user's reports; admin does not automatically inherit private chats. Settings shows safe service status and model label, not secrets.

## API contract
UI communicates via HTTPX with backend URL; propagate verified access token, timeouts and friendly errors. Cache only safe data scoped to user/filter where needed; invalidate on logout. Dashboard remains usable if Groq fails. Use st.navigation or supported multipage API, st.metric, st.dataframe, st.plotly_chart, st.pydeck_chart, st.chat_input/message, st.status, st.expander, st.download_button. Implement only real components. Check desktop and narrower viewport manually; keyboard navigation, non-color status labels and clear date/units.
