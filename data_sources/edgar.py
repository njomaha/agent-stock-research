"""SEC EDGAR-backed FilingSource: filing text + XBRL companyfacts."""
from typing import Any, Optional

import requests

import config
from data_sources.text_utils import extract_item_1a, html_to_text

TICKER_MAP_URL = "https://www.sec.gov/files/company_tickers.json"
SUBMISSIONS_URL = "https://data.sec.gov/submissions/CIK{cik:010d}.json"
COMPANYFACTS_URL = "https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json"
ARCHIVE_URL = "https://www.sec.gov/Archives/edgar/data/{cik}/{accession_nodash}/{doc}"


class EdgarFilingSource:
    """Implements data_sources.base.FilingSource against live SEC EDGAR endpoints."""

    def __init__(self, user_agent: str = config.SEC_EDGAR_USER_AGENT):
        self._session = requests.Session()
        self._session.headers.update({"User-Agent": user_agent, "Accept-Encoding": "gzip, deflate"})
        self._ticker_map: Optional[dict[str, int]] = None
        self._submissions_cache: dict[int, dict[str, Any]] = {}
        self._companyfacts_cache: dict[int, dict[str, Any]] = {}

    # ---- ticker/CIK resolution -------------------------------------------------
    def _get_ticker_map(self) -> dict[str, int]:
        if self._ticker_map is None:
            resp = self._session.get(TICKER_MAP_URL, timeout=15)
            resp.raise_for_status()
            data = resp.json()
            self._ticker_map = {row["ticker"].upper(): row["cik_str"] for row in data.values()}
        return self._ticker_map

    def get_cik(self, ticker: str) -> Optional[int]:
        return self._get_ticker_map().get(ticker.upper())

    def _get_submissions(self, cik: int) -> dict[str, Any]:
        if cik not in self._submissions_cache:
            resp = self._session.get(SUBMISSIONS_URL.format(cik=cik), timeout=15)
            resp.raise_for_status()
            self._submissions_cache[cik] = resp.json()
        return self._submissions_cache[cik]

    # ---- filing text -------------------------------------------------------
    def _find_filings(self, cik: int, form: str) -> list[dict[str, Any]]:
        subs = self._get_submissions(cik)
        recent = subs.get("filings", {}).get("recent", {})
        forms = recent.get("form", [])
        results = []
        for i, f in enumerate(forms):
            if f == form:
                results.append({
                    "accessionNumber": recent["accessionNumber"][i],
                    "primaryDocument": recent["primaryDocument"][i],
                    "reportDate": recent["reportDate"][i],
                    "filingDate": recent["filingDate"][i],
                })
        return results

    def _fetch_document_text(self, cik: int, accession_number: str, primary_doc: str) -> str:
        accession_nodash = accession_number.replace("-", "")
        url = ARCHIVE_URL.format(cik=cik, accession_nodash=accession_nodash, doc=primary_doc)
        resp = self._session.get(url, timeout=30)
        resp.raise_for_status()
        return html_to_text(resp.text)

    def get_10k_risk_text(self, ticker: str, fiscal_year: int) -> str:
        cik = self.get_cik(ticker)
        if cik is None:
            return ""
        filings = [f for f in self._find_filings(cik, "10-K") if f["reportDate"].startswith(str(fiscal_year))]
        if not filings:
            return ""
        filings.sort(key=lambda f: f["filingDate"], reverse=True)
        target = filings[0]
        text = self._fetch_document_text(cik, target["accessionNumber"], target["primaryDocument"])
        return extract_item_1a(text)

    def get_10q_risk_text(self, ticker: str, fiscal_year: int, quarter: str) -> str:
        cik = self.get_cik(ticker)
        if cik is None:
            return ""
        filings = [f for f in self._find_filings(cik, "10-Q") if f["reportDate"].startswith(str(fiscal_year))]
        if not filings:
            return ""
        filings.sort(key=lambda f: f["reportDate"])  # chronological -> Q1, Q2, Q3
        quarter_index = {"Q1": 0, "Q2": 1, "Q3": 2}.get(quarter)
        if quarter_index is None or quarter_index >= len(filings):
            return ""
        target = filings[quarter_index]
        text = self._fetch_document_text(cik, target["accessionNumber"], target["primaryDocument"])
        return extract_item_1a(text)

    # ---- XBRL structured facts ----------------------------------------------
    def get_company_facts(self, ticker: str) -> dict[str, Any]:
        cik = self.get_cik(ticker)
        if cik is None:
            return {}
        if cik not in self._companyfacts_cache:
            resp = self._session.get(COMPANYFACTS_URL.format(cik=cik), timeout=20)
            resp.raise_for_status()
            self._companyfacts_cache[cik] = resp.json()
        return self._companyfacts_cache[cik]
