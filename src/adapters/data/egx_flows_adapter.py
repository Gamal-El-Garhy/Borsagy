import re
from html.parser import HTMLParser

import httpx

type FlowBreakdown = dict[str, object]


class _TableParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.rows: list[list[str]] = []
        self._row: list[str] | None = None
        self._cell: list[str] | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag = tag.casefold()
        if tag == "tr":
            self._row = []
        elif tag in {"td", "th"} and self._row is not None:
            self._cell = []

    def handle_endtag(self, tag: str) -> None:
        tag = tag.casefold()
        if tag in {"td", "th"} and self._row is not None and self._cell is not None:
            self._row.append(" ".join(" ".join(self._cell).split()))
            self._cell = None
        elif tag == "tr" and self._row is not None:
            if self._row:
                self.rows.append(self._row)
            self._row = None

    def handle_data(self, data: str) -> None:
        if self._cell is not None:
            self._cell.append(data.strip())


class EGXFlowsAdapter:
    """Read investor flows from EGX's published daily trading summary."""

    OFFICIAL_URL = "https://www.egx.com.eg/English/MarketSummary.aspx"
    UNAVAILABLE_MESSAGE = "Unavailable from EGX source"
    _CATEGORIES = {
        "institutions": ("institution", "المؤسسات"),
        "individuals": ("individual", "الأفراد", "افراد"),
        "egyptians": ("egyptian", "المصريين", "مصري"),
        "arabs": ("arab", "العرب", "عرب"),
        "foreigners": ("foreign", "الأجانب", "اجانب"),
    }

    def __init__(
        self,
        timeout: float = 8.0,
        client: httpx.Client | None = None,
    ) -> None:
        if timeout <= 0:
            raise ValueError("timeout must be positive")
        self.timeout = timeout
        self.client = client

    def fetch(self) -> FlowBreakdown:
        try:
            if self.client is None:
                response = httpx.get(self.OFFICIAL_URL, timeout=self.timeout)
            else:
                response = self.client.get(self.OFFICIAL_URL, timeout=self.timeout)
            response.raise_for_status()
        except httpx.HTTPError:
            return self._unavailable()

        parsed = self.parse_html(response.text)
        return parsed if parsed is not None else self._unavailable()

    @classmethod
    def parse_html(cls, html: str) -> FlowBreakdown | None:
        parser = _TableParser()
        parser.feed(html)
        parsed: dict[str, dict[str, float]] = {}
        rows = parser.rows
        header_row = next(
            (
                row
                for row in rows
                if cls._column_index(row, ("buy", "purchase", "شراء")) is not None
                and cls._column_index(row, ("sell", "sale", "بيع")) is not None
            ),
            None,
        )
        if header_row is None:
            return None
        buy_index = cls._column_index(header_row, ("buy", "purchase", "شراء"))
        sell_index = cls._column_index(header_row, ("sell", "sale", "بيع"))
        net_index = cls._column_index(header_row, ("net", "صافي"))
        if buy_index is None or sell_index is None:
            return None

        for row in rows:
            category = cls._category(row)
            if category is None or len(row) <= max(buy_index, sell_index):
                continue
            buy = cls._parse_number(row[buy_index])
            sell = cls._parse_number(row[sell_index])
            if buy is None or sell is None:
                continue
            net = (
                cls._parse_number(row[net_index])
                if net_index is not None and len(row) > net_index
                else None
            )
            parsed[category] = {
                "buy": buy,
                "sell": sell,
                "net": net if net is not None else buy - sell,
            }

        if len(parsed) < 2:
            return None
        return {
            "available": True,
            "investor_types": {
                category: parsed[category]
                for category in ("institutions", "individuals")
                if category in parsed
            },
            "nationality": {
                category: parsed[category]
                for category in ("egyptians", "arabs", "foreigners")
                if category in parsed
            },
        }

    @classmethod
    def _category(cls, row: list[str]) -> str | None:
        for cell in row:
            normalized = cell.casefold().strip()
            for category, aliases in cls._CATEGORIES.items():
                if any(alias in normalized for alias in aliases):
                    return category
        return None

    @staticmethod
    def _column_index(row: list[str], aliases: tuple[str, ...]) -> int | None:
        for index, cell in enumerate(row):
            normalized = cell.casefold().strip()
            if any(alias in normalized for alias in aliases):
                return index
        return None

    @staticmethod
    def _parse_number(value: str) -> float | None:
        normalized = value.replace(",", "").replace("\xa0", "").strip()
        match = re.fullmatch(r"\(?\s*(-?\d+(?:\.\d+)?)\s*\)?%?", normalized)
        if match is None:
            return None
        number = float(match.group(1))
        return -abs(number) if normalized.startswith("(") else number

    @classmethod
    def _unavailable(cls) -> FlowBreakdown:
        return {
            "available": False,
            "message": cls.UNAVAILABLE_MESSAGE,
            "source": cls.OFFICIAL_URL,
        }
