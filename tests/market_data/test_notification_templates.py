from acciones_ud.market_data.domain.notification_templates import (
    DEFAULT_FRONTEND_URL,
    MAX_SMS,
    render_payload,
)


def test_admin_announcement_uses_the_administrator_message():
    content = render_payload(
        "admin_announcement",
        {"title": "Mantenimiento", "message": "La plataforma estará fuera de servicio."},
    )
    assert content.title == "Mantenimiento"
    assert content.body == "La plataforma estará fuera de servicio."
    assert content.subject == "Mantenimiento"
    assert content.severity == "info"
    assert content.action_url == f"{DEFAULT_FRONTEND_URL}/dashboard"
    assert "Mantenimiento" in content.email_text
    assert f"Abrir Acciones UD: {DEFAULT_FRONTEND_URL}/dashboard" in content.email_text
    assert "fuera de servicio" in content.email_html
    assert f'href="{DEFAULT_FRONTEND_URL}/dashboard"' in content.email_html
    assert "Mantenimiento" in content.telegram_text
    assert f'<a href="{DEFAULT_FRONTEND_URL}/dashboard">' in content.telegram_text


def test_price_changes_renders_a_spanish_alert():
    content = render_payload(
        "price_changes",
        {
            "symbol": "AAPL",
            "comparator": "above",
            "threshold": "200.00",
            "observed_price": "200.15",
            "observed_at": "2026-11-30T15:15:00Z",
        },
    )
    assert content.title == "Alerta de precio: AAPL"
    assert content.body == "AAPL cotiza en 200.15 USD y activó tu alerta (≥ 200.00 USD)."
    assert content.subject == "AAPL alcanzó tu objetivo de 200.00 USD"
    assert content.sms_text == "Acciones UD: AAPL 200.15 USD ≥ 200.00 USD."
    assert content.severity == "info"


def test_order_execution_and_order_update_are_specific():
    execution = render_payload(
        "order_executions",
        {
            "instrument": "AAPL",
            "side": "buy",
            "qty": "10",
            "price": "200.15",
            "reference_commission": "4.00",
            "executed_at": "2026-11-30T15:15:00Z",
        },
    )
    assert execution.title == "Orden ejecutada: compra de AAPL"
    assert execution.body == (
        "Se ejecutaron 10 AAPL a 200.15 USD. Comisión estimada: 4.00 USD."
    )
    assert execution.severity == "success"

    scheduled = render_payload(
        "order_updates",
        {
            "order_id": "order-1",
            "cause": "scheduled",
            "scheduled_for": "2026-11-30T15:30:00Z",
        },
    )
    assert scheduled.title == "Orden programada"
    assert scheduled.body.startswith("Tu orden quedó programada para ")
    assert scheduled.severity == "info"

    unknown = render_payload("order_updates", {"cause": "something_new"})
    assert unknown.title == "Actualización de tu orden"
    assert unknown.body == "Tu orden tuvo una actualización."


def test_market_events_and_schedule_changes():
    opened = render_payload(
        "market_open",
        {
            "event": "market_open",
            "observed_at": "2026-11-30T14:30:00Z",
            "next_open": "2026-12-01T14:30:00Z",
        },
    )
    assert opened.title == "Mercado abierto"
    assert "El mercado abrió a las " in opened.body
    assert "Próxima apertura:" in opened.body

    closed = render_payload(
        "market_close",
        {
            "event": "market_close",
            "observed_at": "2026-11-30T21:00:00Z",
            "next_close": "2026-12-01T21:00:00Z",
        },
    )
    assert closed.title == "Mercado cerrado"
    assert "El mercado cerró a las " in closed.body

    changed = render_payload(
        "market_schedule_changes",
        {
            "change_id": "change-1",
            "market": "NYSE",
            "effective_from": "2026-12-01",
            "before": {"open_time": "09:30", "close_time": "16:00"},
            "after": {"open_time": "10:00", "close_time": "16:00"},
        },
    )
    assert changed.title == "Cambio de horario: NYSE"
    assert "10:00 a 16:00 ET" in changed.body
    assert "Antes: 09:30 a 16:00 ET." in changed.body


def test_balance_changes_cover_transfers_and_account_activity():
    transfer = render_payload(
        "balance_changes",
        {
            "direction": "INCOMING",
            "amount": "1500.00",
            "currency": "USD",
            "sandbox_notice": "Virtual funds.",
        },
    )
    assert transfer.title == "Depósito completado"
    assert "1,500.00 USD" in transfer.body
    assert "sandbox" in transfer.body
    assert transfer.severity == "success"

    activity = render_payload(
        "balance_changes",
        {
            "side": "sell",
            "symbol": "MSFT",
            "qty": "2",
            "price": "410.50",
            "currency": "USD",
        },
    )
    assert activity.title == "Movimiento de tu cuenta: MSFT"
    assert activity.body == "Se registró una venta de 2 MSFT a 410.50 USD."


def test_daily_summary_broker_link_and_proposal_updates():
    summary = render_payload(
        "daily_summary",
        {
            "report_type": "daily_summary",
            "period": {"from": "2026-11-29", "to": "2026-11-29"},
            "executions_count": 3,
            "volume": "1200.00",
            "realized_pnl": "25.50",
            "unrealized_pnl": "-10.00",
            "profitability": "2.13",
            "commissions": "4.00",
        },
    )
    assert summary.title == "Resumen diario de tu portafolio"
    assert "Periodo: 29 nov 2026." in summary.body
    assert "Ejecuciones: 3." in summary.body
    assert "Rentabilidad: 2.13%." in summary.body

    link = render_payload("broker_link_updates", {"status": "active"})
    assert link.title == "Comisionista vinculado"
    assert link.severity == "success"

    proposal = render_payload("proposal_updates", {"status": "approved"})
    assert proposal.title == "Propuesta aprobada"
    assert proposal.severity == "success"

    message = render_payload(
        "proposal_updates", {"proposal_id": "p-1", "message_id": "m-1"}
    )
    assert message.title == "Nuevo mensaje en tu propuesta"


def test_missing_values_fallback_and_html_is_escaped():
    content = render_payload("unknown_event", {"anything": "value"})
    assert content.title == "Aviso de Acciones UD"
    assert content.body == "Tienes una actualización en tu cuenta."

    escaped = render_payload(
        "admin_announcement",
        {"title": "<b>Aviso</b>", "message": "Usa <script>alert(1)</script>"},
    )
    assert "&lt;b&gt;Aviso&lt;/b&gt;" in escaped.email_html
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in escaped.email_html
    assert "&lt;b&gt;Aviso&lt;/b&gt;" in escaped.telegram_text
    assert "<script>" not in escaped.email_html


def test_sms_is_clipped_to_the_channel_limit():
    content = render_payload(
        "admin_announcement",
        {"title": "Aviso", "message": "x" * 500},
    )
    assert len(content.sms_text) == MAX_SMS
    assert content.sms_text.endswith("...")


def test_frontend_url_is_configurable_and_sms_has_no_link():
    content = render_payload(
        "price_changes",
        {"symbol": "AAPL", "threshold": "200.00", "observed_price": "200.15"},
        "https://example.test/",
    )
    assert content.action_url == "https://example.test/dashboard"
    assert "https://example.test/dashboard" in content.email_text
    assert "https://example.test/dashboard" in content.email_html
    assert "https://example.test/dashboard" in content.telegram_text
    assert "https://example.test/dashboard" not in content.sms_text
