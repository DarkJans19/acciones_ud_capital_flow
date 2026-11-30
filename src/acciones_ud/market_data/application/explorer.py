"""RF-24: live market explorer page combining the catalog with batch quotes.

The page is one HTTP round trip: a catalog page (filtered and paged), the
exchange list, a batch snapshot for the page's symbols and the market clock.
Quotes and clock degrade to "not available" instead of failing the page, so a
provider outage never hides the catalog the user is browsing.
"""

import asyncio
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from acciones_ud.market_data.application.catalog import CatalogService
from acciones_ud.market_data.domain.entities import (
    Freshness,
    Instrument,
    Market,
    Snapshot,
)
from acciones_ud.market_data.domain.freshness import annotate
from acciones_ud.market_data.domain.ports import (
    AlpacaBrokerMarketPort,
    AlpacaDataPort,
    CatalogWorkFactory,
)
from acciones_ud.market_data.domain.search import normalize_optional_query
from acciones_ud.shared.domain.alpaca_errors import AlpacaError
from acciones_ud.shared.domain.clock import Clock

QUOTE_TIMEOUT_SECONDS = 3.0
# Denser than /instruments/search (50): this page sits under a chart.
EXPLORER_PAGE_SIZE = 20


@dataclass(frozen=True)
class ExplorerAsset:
    instrument: Instrument
    snapshot: Snapshot | None
    freshness: Freshness

    @property
    def price(self) -> Decimal | None:
        return None if self.snapshot is None else self.snapshot.last_trade_price

    @property
    def change_ratio(self) -> Decimal | None:
        if self.snapshot is None:
            return None
        price, previous = self.snapshot.last_trade_price, self.snapshot.previous_close
        if price is None or previous is None or previous == 0:
            return None
        return (price - previous) / previous


@dataclass(frozen=True)
class ExplorerView:
    assets: list[ExplorerAsset]
    markets: list[Market]
    total: int
    page: int
    page_size: int
    retrieved_at: datetime
    market_open: bool | None

    @property
    def quotes_unavailable(self) -> bool:
        return any(asset.price is None for asset in self.assets)


class ExplorerService:
    def __init__(
        self,
        uow: CatalogWorkFactory,
        catalog: CatalogService,
        data: AlpacaDataPort,
        broker: AlpacaBrokerMarketPort,
        clock: Clock,
        feed: str,
        threshold_seconds: int,
    ) -> None:
        self.uow = uow
        self.catalog = catalog
        self.data = data
        self.broker = broker
        self.clock = clock
        self.feed = feed
        self.threshold_seconds = threshold_seconds

    async def explore(
        self, query: str, exchange: str | None, page: int
    ) -> ExplorerView:
        normalized = normalize_optional_query(query)
        await self.catalog.ensure_fresh()
        async with self.uow() as work:
            instruments, total = await work.instruments.search(
                normalized, exchange, None, page, EXPLORER_PAGE_SIZE
            )
            markets = await work.instruments.exchanges()

        quotes = await self._quotes([item.symbol for item in instruments])
        market_open = await self._market_open()
        now = self.clock.now()
        return ExplorerView(
            assets=[
                self._asset(item, quotes.get(item.symbol), now) for item in instruments
            ],
            markets=markets,
            total=total,
            page=page,
            page_size=EXPLORER_PAGE_SIZE,
            retrieved_at=now,
            market_open=market_open,
        )

    async def _quotes(self, symbols: list[str]) -> dict[str, Snapshot]:
        if not symbols:
            return {}
        try:
            return await asyncio.wait_for(
                self.data.snapshots(symbols), timeout=QUOTE_TIMEOUT_SECONDS
            )
        except (TimeoutError, AlpacaError):
            return {}

    async def _market_open(self) -> bool | None:
        try:
            clock = await asyncio.wait_for(
                self.broker.clock(), timeout=QUOTE_TIMEOUT_SECONDS
            )
        except (TimeoutError, AlpacaError):
            return None
        return clock.is_open

    def _asset(
        self, instrument: Instrument, snapshot: Snapshot | None, now: datetime
    ) -> ExplorerAsset:
        feed = self.feed if snapshot is None else snapshot.feed
        as_of = None if snapshot is None else snapshot.quote_updated_at
        return ExplorerAsset(
            instrument=instrument,
            snapshot=snapshot,
            freshness=annotate(
                instrument.asset_class,
                feed,
                as_of,
                now,
                self.threshold_seconds,
                False,
            ),
        )
