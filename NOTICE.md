A-Stock Streamlit Cloud Dashboard

This project contains code adapted from:

a-stock-data
Original author: Simon Lin (GitHub: simonlin1212)
Original repository: https://github.com/simonlin1212/a-stock-data
Original license: Apache License 2.0

The original a-stock-data code has been modified and integrated into a
Streamlit-based A-share data dashboard. The original SKILL.md is included
for attribution and reference.

Cloud-specific modifications in this package include:
- A Streamlit mobile/web interface around reusable endpoint functions.
- Cloud mode that hides mootdx/TDX TCP functions that are unsuitable for
  Streamlit Community Cloud.
- Manual invocation of higher-risk Eastmoney endpoints instead of polling.
- GitHub/Streamlit deployment files and documentation.

Market data is fetched at runtime from third-party public data sources.
Availability and terms of those data sources are controlled by their
respective providers.
