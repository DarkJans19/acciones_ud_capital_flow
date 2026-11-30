from datetime import UTC, datetime
from decimal import Decimal
from uuid import uuid4

from fastapi.testclient import TestClient

from acciones_ud.config.settings import Settings
from acciones_ud.identity.adapters.inbound.http.deps import get_current_user
from acciones_ud.identity.domain.models import CurrentUser
from acciones_ud.main import create_app
from acciones_ud.market_data.adapters.outbound.alpaca.fake_broker import (
    FakeAlpacaBrokerMarket,
    instrument,
)
from acciones_ud.market_data.adapters.outbound.alpaca.fake_data import FakeAlpacaData
from acciones_ud.market_data.application.catalog import CatalogService
from acciones_ud.market_data.application.explorer import ExplorerService
from acciones_ud.market_data.domain.entities import Snapshot
from acciones_ud.shared.domain.alpaca_errors import AlpacaUnavailable
from tests.support.clock import FakeClock
from tests.support.market_fakes import MemoryInstruments, catalog_uow

NOW = datetime(2026, 1, 2, tzinfo=UTC)
QUOTE_TIME = datetime(2026, 1, 2, 12, tzinfo=UTC)
THRESHOLD_SECONDS = 900


def build(
    api_settings: Settings,
    repository: MemoryInstruments,
    data: FakeAlpacaData | None = None,
    broker: FakeAlpacaBrokerMarket | None = None,
) -> TestClient:
    app = create_app(api_settings)
    app.dependency_overrides[get_current_user] = lambda: CurrentUser(
        uuid4(),
        uuid4(),
        "ana@example.com",
        "active",
        True,
        frozenset({"investor"}),
        frozenset({"market:read"}),
    )
    catalog = CatalogService(
        catalog_uow(repository), FakeAlpacaBrokerMarket(), FakeClock(NOW), 24
    )
    app.state.explorer_service = ExplorerService(
        catalog_uow(repository),
        catalog,
        data or FakeAlpacaData(),
        broker or FakeAlpacaBrokerMarket(),
        FakeClock(NOW),
        "iex",
        THRESHOLD_SECONDS,
    )
    return TestClient(app)


def repository() -> MemoryInstruments:
    return MemoryInstruments(
        [
            instrument("AAPL", name="Apple Inc.", exchange="NASDAQ"),
            instrument("MSFT", name="Microsoft Corporation", exchange="NASDAQ"),
            instrument("XOM", name="Exxon Mobil", exchange="NYSE", tradable=False),
        ],
        last_reload=NOW,
    )


def snapshot(price: str, previous: str | None = "100") -> Snapshot:
    return Snapshot(
        last_trade_price=Decimal(price),
        previous_close=None if previous is None else Decimal(previous),
        quote_updated_at=QUOTE_TIME,
        feed="iex",
    )


def test_requires_authentication(api_settings: Settings) -> None:
    client = TestClient(create_app(api_settings))
    assert client.get("/api/v1/instruments/explorer").status_code == 401


def test_explorer_returns_catalog_quotes_and_markets(api_settings: Settings) -> None:
    data = FakeAlpacaData()
    data.snapshots_value = {
        "AAPL": snapshot("110"),
        "MSFT": snapshot("220"),
        "XOM": snapshot("50"),
    }
    client = build(api_settings, repository(), data)

    response = client.get("/api/v1/instruments/explorer")

    assert response.status_code == 200
    body = response.json()
    assert body["page"] == 1
    assert body["page_size"] == 20
    assert body["total"] == 3
    assert body["source"] == "alpaca"
    assert body["currency"] == "USD"
    assert body["market_open"] is True
    assert body["quotes_unavailable"] is False
    assert body["markets"] == [
        {"code": "NASDAQ", "name": "NASDAQ"},
        {"code": "NYSE", "name": "NYSE"},
    ]
    assert [item["symbol"] for item in body["results"]] == ["AAPL", "MSFT", "XOM"]
    apple = body["results"][0]
    assert apple["price"] == "110"
    assert apple["change_ratio"] == "0.1"
    assert apple["as_of"] == "2026-01-02T12:00:00Z"
    assert apple["feed"] == "iex"
    assert apple["is_delayed"] is False
    assert apple["is_stale"] is False
    assert apple["tradable"] is True
    assert body["results"][2]["tradable"] is False


def test_explorer_filters_by_exchange(api_settings: Settings) -> None:
    client = build(api_settings, repository())

    body = client.get(
        "/api/v1/instruments/explorer", params={"exchange": "NYSE"}
    ).json()

    assert [item["symbol"] for item in body["results"]] == ["XOM"]
    assert body["total"] == 1


def test_blank_query_lists_the_catalog(api_settings: Settings) -> None:
    client = build(api_settings, repository())

    response = client.get("/api/v1/instruments/explorer", params={"q": "   "})

    assert response.status_code == 200
    assert response.json()["total"] == 3


def test_page_beyond_results_is_empty(api_settings: Settings) -> None:
    client = build(api_settings, repository())

    body = client.get("/api/v1/instruments/explorer", params={"page": 2}).json()

    assert body["results"] == []
    assert body["total"] == 3


def test_query_longer_than_fifty_is_rejected(api_settings: Settings) -> None:
    client = build(api_settings, repository())

    response = client.get(
        "/api/v1/instruments/explorer", params={"q": "x" * 51}
    )

    assert response.status_code == 422
    assert response.json()["code"] == "VALIDATION_ERROR"


def test_explorer_degrades_when_quotes_and_clock_fail(
    api_settings: Settings,
) -> None:
    data = FakeAlpacaData()
    data.fail("snapshots", AlpacaUnavailable())
    broker = FakeAlpacaBrokerMarket()
    broker.fail("clock", AlpacaUnavailable())
    client = build(api_settings, repository(), data, broker)

    response = client.get("/api/v1/instruments/explorer")

    assert response.status_code == 200
    body = response.json()
    assert body["market_open"] is None
    assert body["quotes_unavailable"] is True
    assert [item["price"] for item in body["results"]] == [None, None, None]
    assert [item["change_ratio"] for item in body["results"]] == [None, None, None]


def test_missing_previous_close_leaves_change_ratio_empty(
    api_settings: Settings,
) -> None:
    data = FakeAlpacaData()
    data.snapshots_value = {"AAPL": snapshot("110", previous=None)}
    client = build(api_settings, repository(), data)

    body = client.get("/api/v1/instruments/explorer").json()

    apple = next(item for item in body["results"] if item["symbol"] == "AAPL")
    assert apple["price"] == "110"
    assert apple["change_ratio"] is None
