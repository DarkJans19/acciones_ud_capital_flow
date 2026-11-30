"""Plantillas en español para las notificaciones de Acciones UD."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal, InvalidOperation
from html import escape
from typing import Literal, cast
from zoneinfo import ZoneInfo

from acciones_ud.market_data.domain.entities import Notification

Severity = Literal["info", "success", "warning", "error"]
BOGOTA = ZoneInfo("America/Bogota")
DEFAULT_FRONTEND_URL = "https://front-acccionesud.onrender.com"
MAX_SMS = 160
MONTHS = (
    "ene",
    "feb",
    "mar",
    "abr",
    "may",
    "jun",
    "jul",
    "ago",
    "sep",
    "oct",
    "nov",
    "dic",
)


@dataclass(frozen=True)
class NotificationContent:
    title: str
    body: str
    subject: str
    email_text: str
    email_html: str
    sms_text: str
    telegram_text: str
    severity: Severity = "info"
    action_url: str | None = None


@dataclass(frozen=True)
class _Draft:
    title: str
    body: str
    subject: str
    sms: str
    severity: Severity = "info"
    action_url: str | None = None


def render_notification(
    notification: Notification,
    frontend_url: str = DEFAULT_FRONTEND_URL,
) -> NotificationContent:
    """Render one persisted notification without touching the database."""
    return render_payload(notification.event_type, notification.payload, frontend_url)


def render_payload(
    event_type: str,
    payload: Mapping[str, object],
    frontend_url: str = DEFAULT_FRONTEND_URL,
) -> NotificationContent:
    builder = _BUILDERS.get(event_type, _generic)
    try:
        draft = builder(payload)
    except Exception:
        draft = _generic(payload)
    return _finish(draft, frontend_url)


def _finish(draft: _Draft, frontend_url: str) -> NotificationContent:
    title = draft.title.strip() or "Aviso de Acciones UD"
    body = draft.body.strip() or "Tienes una actualización en tu cuenta."
    subject = draft.subject.strip() or title
    action_url = draft.action_url
    if action_url is None and frontend_url.strip():
        action_url = f"{frontend_url.rstrip('/')}/dashboard"
    action_line = f"\n\nAbrir Acciones UD: {action_url}" if action_url else ""
    email_text = (
        f"{title}\n\n{body}{action_line}\n\nAcciones UD · Aviso automático"
    )
    telegram_link = (
        f'\n\n<a href="{escape(action_url)}">Abrir Acciones UD</a>'
        if action_url
        else ""
    )
    return NotificationContent(
        title=title,
        body=body,
        subject=subject,
        email_text=email_text,
        email_html=_email_html(title, body, draft.severity, action_url),
        sms_text=_clip(draft.sms.strip() or body),
        telegram_text=f"<b>{escape(title)}</b>\n\n{escape(body)}{telegram_link}",
        severity=draft.severity,
        action_url=action_url,
    )


def _email_html(
    title: str,
    body: str,
    severity: Severity,
    action_url: str | None,
) -> str:
    colors: dict[Severity, str] = {
        "info": "#2563eb",
        "success": "#047857",
        "warning": "#b45309",
        "error": "#b91c1c",
    }
    color = colors[severity]
    paragraphs = "".join(
        f'<p style="margin:0 0 12px;line-height:1.6;color:#334155;">{escape(line)}</p>'
        for line in body.splitlines()
        if line.strip()
    )
    cta = (
        f'<p style="margin:24px 0 0;"><a href="{escape(action_url)}" '
        'style="display:inline-block;padding:10px 18px;background:#1d4ed8;'
        'color:#ffffff;text-decoration:none;border-radius:6px;font-weight:bold;">'
        "Abrir Acciones UD</a></p>"
        if action_url
        else ""
    )
    return (
        '<!doctype html><html lang="es"><body style="margin:0;padding:24px;'
        'background:#f8fafc;font-family:Arial,Helvetica,sans-serif;">'
        f'<div style="max-width:560px;margin:0 auto;padding:24px;background:#ffffff;'
        f'border-left:4px solid {color};border-radius:8px;">'
        f'<h1 style="margin:0 0 16px;font-size:20px;line-height:1.3;color:#0f172a;">'
        f"{escape(title)}</h1>{paragraphs}{cta}"
        '<p style="margin:24px 0 0;font-size:12px;color:#64748b;">'
        "Acciones UD · Aviso automático</p></div></body></html>"
    )


def _clip(text: str) -> str:
    compact = " ".join(text.split())
    if len(compact) <= MAX_SMS:
        return compact
    return compact[: MAX_SMS - 3].rstrip() + "..."


def _text(payload: Mapping[str, object], key: str, default: str = "") -> str:
    value = payload.get(key)
    if value is None:
        return default
    text = str(value).strip()
    return text or default


def _decimal(value: object) -> Decimal | None:
    if value is None or value == "":
        return None
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None


def _money(value: object, currency: object = "USD") -> str:
    number = _decimal(value)
    if number is None:
        return "—"
    suffix = str(currency).strip() if currency else ""
    return f"{number:,.2f} {suffix}".strip()


def _qty(value: object) -> str:
    number = _decimal(value)
    if number is None:
        return "—"
    return format(number.normalize(), "f")


def _percent(value: object) -> str:
    if value is None or value == "":
        return "—"
    text = str(value).strip()
    if text.endswith("%"):
        return text
    number = _decimal(value)
    if number is None:
        return text
    return f"{number:,.2f}%"


def _format_date(value: date) -> str:
    return f"{value.day} {MONTHS[value.month - 1]} {value.year}"


def _date(
    value: object,
    tz: ZoneInfo = BOGOTA,
    with_time: bool = True,
) -> str:
    if value is None or value == "":
        return "—"
    text = str(value)
    if len(text) == 10 and text[4] == "-" and text[7] == "-":
        try:
            return _format_date(date.fromisoformat(text))
        except ValueError:
            return text
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        try:
            return _format_date(date.fromisoformat(text))
        except ValueError:
            return text
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    local = parsed.astimezone(tz)
    if not with_time:
        return _format_date(local.date())
    return f"{_format_date(local.date())}, {local:%H:%M}"


def _period(value: object) -> str:
    if not isinstance(value, dict):
        return "—"
    data = cast("dict[str, object]", value)
    start = _date(data.get("from"), with_time=False)
    end = _date(data.get("to"), with_time=False)
    return start if start == end else f"{start} a {end}"


def _schedule(value: object) -> str:
    if not isinstance(value, dict):
        return "sin cambios"
    data = cast("dict[str, object]", value)
    if bool(data.get("closed")):
        return "cerrado"
    open_time = data.get("open_time") or data.get("default_open_time")
    close_time = data.get("close_time") or data.get("default_close_time")
    if open_time and close_time:
        return f"{str(open_time)[:5]} a {str(close_time)[:5]} ET"
    return "sin cambios"


def _side(payload: Mapping[str, object]) -> str:
    return {"buy": "compra", "sell": "venta"}.get(_text(payload, "side").lower(), "operación")


def _comparator(value: object) -> str:
    return {"above": "≥", "below": "≤", "crosses": "cruzó"}.get(str(value), "alcanzó")


def _admin(payload: Mapping[str, object]) -> _Draft:
    title = _text(payload, "title", "Comunicado de Acciones UD")
    message = _text(payload, "message", "Tienes un nuevo comunicado.")
    return _Draft(title, message, title, message)


def _price(payload: Mapping[str, object]) -> _Draft:
    symbol = _text(payload, "symbol", "tu instrumento").upper()
    observed = _money(payload.get("observed_price"))
    threshold = _money(payload.get("threshold"))
    comparator = _comparator(payload.get("comparator"))
    if observed != "—" and threshold != "—":
        body = f"{symbol} cotiza en {observed} y activó tu alerta ({comparator} {threshold})."
        sms = f"Acciones UD: {symbol} {observed} {comparator} {threshold}."
        subject = f"{symbol} alcanzó tu objetivo de {threshold}"
    elif threshold != "—":
        body = f"{symbol} activó tu alerta ({comparator} {threshold})."
        sms = f"Acciones UD: {symbol} activó tu alerta ({comparator} {threshold})."
        subject = f"{symbol} alcanzó tu objetivo de {threshold}"
    else:
        body = f"{symbol} activó tu alerta de precio."
        sms = f"Acciones UD: {symbol} activó tu alerta de precio."
        subject = f"Alerta de precio: {symbol}"
    return _Draft(
        title=f"Alerta de precio: {symbol}",
        body=body,
        subject=subject,
        sms=sms,
    )


def _order_execution(payload: Mapping[str, object]) -> _Draft:
    symbol = _text(payload, "instrument", "el instrumento").upper()
    side = _side(payload)
    qty = _qty(payload.get("qty"))
    price = _money(payload.get("price"))
    commission = _money(payload.get("reference_commission"))
    body = f"Se ejecutaron {qty} {symbol} a {price}."
    if commission != "—":
        body += f" Comisión estimada: {commission}."
    return _Draft(
        title=f"Orden ejecutada: {side} de {symbol}",
        body=body,
        subject=f"Tu {side} de {qty} {symbol} fue ejecutada",
        sms=f"Acciones UD: {side} {qty} {symbol} a {price} ejecutada.",
        severity="success",
    )


def _order_update(payload: Mapping[str, object]) -> _Draft:
    cause = _text(payload, "cause")
    scheduled = _date(payload.get("scheduled_for"))
    variants: dict[str, tuple[str, str, Severity]] = {
        "scheduled": (
            "Orden programada",
            f"Tu orden quedó programada para {scheduled}.",
            "info",
        ),
        "price_changed": (
            "Reautoriza tu orden",
            "El precio cambió y necesitas reautorizar la orden.",
            "warning",
        ),
        "broker_review": (
            "Orden en revisión",
            "Tu orden fue enviada al comisionista para revisión.",
            "info",
        ),
        "trading_halted": (
            "Negociación pausada",
            "La negociación está pausada; reintentaremos tu orden.",
            "warning",
        ),
        "account_trading_restricted": (
            "Cuenta restringida",
            "Tu cuenta tiene una restricción de negociación.",
            "error",
        ),
        "provider_order_not_found": (
            "Orden en revisión",
            "No encontramos la orden en el proveedor; la revisaremos.",
            "warning",
        ),
        "reauthorization_timeout": (
            "Reautorización expirada",
            "El tiempo para reautorizar tu orden expiró.",
            "warning",
        ),
        "reauthorization_rejected": (
            "Reautorización rechazada",
            "La reautorización de tu orden fue rechazada.",
            "warning",
        ),
        "expired": ("Orden expirada", "Tu orden expiró sin ejecutarse.", "warning"),
        "returned_for_changes": (
            "Orden devuelta",
            "El comisionista devolvió tu orden para cambios.",
            "warning",
        ),
        "schedule_change": (
            "Orden reprogramada",
            "El horario del mercado cambió y tu orden se reprogramó.",
            "info",
        ),
        "submission_started": (
            "Orden en proceso",
            "Tu orden se está enviando al mercado.",
            "info",
        ),
        "INSUFFICIENT_BUYING_POWER": (
            "Fondos insuficientes",
            "No tienes poder de compra suficiente para esta orden.",
            "error",
        ),
        "INSUFFICIENT_POSITION": (
            "Acciones insuficientes",
            "No tienes acciones disponibles suficientes para esta venta.",
            "error",
        ),
        "ORDER_REJECTED": (
            "Orden rechazada",
            "El proveedor rechazó la orden. Revisa los detalles en la plataforma.",
            "error",
        ),
        "ALPACA_UNAVAILABLE": (
            "Proveedor no disponible",
            "No pudimos enviar tu orden porque el proveedor no está disponible. Reintentaremos.",
            "warning",
        ),
        "ALPACA_RATE_LIMITED": (
            "Proveedor ocupado",
            "El proveedor está limitando solicitudes. Reintentaremos tu orden.",
            "warning",
        ),
        "ASSET_NOT_TRADABLE": (
            "Instrumento no negociable",
            "El instrumento ya no está disponible para negociar.",
            "error",
        ),
        "VALIDATION_ERROR": (
            "Orden inválida",
            "La orden no pasó la validación. Revisa los datos.",
            "error",
        ),
    }
    title, body, severity = variants.get(
        cause,
        ("Actualización de tu orden", "Tu orden tuvo una actualización.", "info"),
    )
    if cause == "broker_review" and scheduled != "—":
        body = f"Tu orden fue enviada al comisionista para revisión. Programada para {scheduled}."
    if cause == "scheduled" and scheduled == "—":
        body = "Tu orden quedó programada."
    return _Draft(title, body, title, body, severity)


def _market_open(payload: Mapping[str, object]) -> _Draft:
    observed = _date(payload.get("observed_at"))
    next_open = _date(payload.get("next_open"))
    body = f"El mercado abrió a las {observed}." if observed != "—" else "El mercado abrió."
    if next_open != "—":
        body += f" Próxima apertura: {next_open}."
    return _Draft(
        title="Mercado abierto",
        body=body,
        subject="El mercado abrió",
        sms=f"Acciones UD: mercado abierto desde {observed}."
        if observed != "—"
        else "Acciones UD: mercado abierto.",
    )


def _market_close(payload: Mapping[str, object]) -> _Draft:
    observed = _date(payload.get("observed_at"))
    next_close = _date(payload.get("next_close"))
    body = f"El mercado cerró a las {observed}." if observed != "—" else "El mercado cerró."
    if next_close != "—":
        body += f" Próximo cierre: {next_close}."
    return _Draft(
        title="Mercado cerrado",
        body=body,
        subject="El mercado cerró",
        sms=f"Acciones UD: mercado cerrado desde {observed}."
        if observed != "—"
        else "Acciones UD: mercado cerrado.",
    )


def _schedule_change(payload: Mapping[str, object]) -> _Draft:
    market = _text(payload, "market") or _text(payload, "scope", "el mercado")
    effective = _date(payload.get("effective_from"), with_time=False)
    after = _schedule(payload.get("after"))
    before = _schedule(payload.get("before"))
    body = (
        f"A partir del {effective}, el horario será {after}."
        if effective != "—"
        else f"El horario será {after}."
    )
    if before != "sin cambios":
        body += f" Antes: {before}."
    sms = (
        f"Acciones UD: {market.upper()} cambia su horario desde {effective}: {after}."
        if effective != "—"
        else f"Acciones UD: {market.upper()} cambia su horario: {after}."
    )
    return _Draft(
        title=f"Cambio de horario: {market.upper()}",
        body=body,
        subject=f"Cambio de horario en {market.upper()}",
        sms=sms,
    )


def _balance(payload: Mapping[str, object]) -> _Draft:
    direction = _text(payload, "direction").upper()
    if direction in {"INCOMING", "OUTGOING"}:
        incoming = direction == "INCOMING"
        label = "Depósito" if incoming else "Retiro"
        amount = _money(payload.get("amount"), payload.get("currency", "USD"))
        body = (
            f"Tu {label.lower()} de {amount} fue procesado. "
            "Fondos virtuales del entorno sandbox de Alpaca; no representan dinero real."
        )
        return _Draft(
            title=f"{label} completado",
            body=body,
            subject=f"{label} de {amount} completado",
            sms=f"Acciones UD: {label.lower()} de {amount} completado.",
            severity="success",
        )
    symbol = _text(payload, "symbol")
    if symbol:
        side = _side(payload)
        qty = _qty(payload.get("qty"))
        price = _money(payload.get("price"), payload.get("currency", "USD"))
        body = f"Se registró una {side} de {qty} {symbol.upper()} a {price}."
        return _Draft(
            title=f"Movimiento de tu cuenta: {symbol.upper()}",
            body=body,
            subject=f"Movimiento de tu cuenta: {symbol.upper()}",
            sms=f"Acciones UD: {side} {qty} {symbol.upper()} a {price}.",
            severity="success",
        )
    return _generic(payload)


def _daily_summary(payload: Mapping[str, object]) -> _Draft:
    monthly = _text(payload, "report_type") == "monthly"
    kind = "mensual" if monthly else "diario"
    period = _period(payload.get("period"))
    executions = _text(payload, "executions_count", "0")
    volume = _money(payload.get("volume"))
    realized = _money(payload.get("realized_pnl"))
    unrealized = _money(payload.get("unrealized_pnl"))
    profitability = _percent(payload.get("profitability"))
    commissions = _money(payload.get("commissions"))
    body = (
        f"Periodo: {period}. Ejecuciones: {executions}. Volumen: {volume}. "
        f"P&L realizado: {realized}. P&L no realizado: {unrealized}. "
        f"Rentabilidad: {profitability}. Comisiones: {commissions}."
    )
    return _Draft(
        title=f"Resumen {kind} de tu portafolio",
        body=body,
        subject=f"Tu resumen {kind} de Acciones UD",
        sms=f"Acciones UD: resumen {kind} listo. P&L realizado: {realized}.",
    )


def _broker_link(payload: Mapping[str, object]) -> _Draft:
    status = _text(payload, "status")
    variants: dict[str, tuple[str, str, Severity]] = {
        "requested": ("Solicitud enviada", "Tu solicitud de vínculo fue enviada.", "info"),
        "active": (
            "Comisionista vinculado",
            "Tu vínculo con el comisionista está activo.",
            "success",
        ),
        "declined": ("Solicitud rechazada", "El comisionista rechazó la solicitud.", "warning"),
        "canceled": ("Solicitud cancelada", "La solicitud de vínculo fue cancelada.", "warning"),
        "expired": ("Solicitud expirada", "La solicitud de vínculo expiró.", "warning"),
        "ended": ("Vínculo finalizado", "El vínculo con el comisionista finalizó.", "info"),
    }
    title, body, severity = variants.get(
        status,
        (
            "Actualización de vínculo",
            "El estado de tu vínculo con el comisionista cambió.",
            "info",
        ),
    )
    return _Draft(title, body, f"Vínculo con comisionista: {title}", body, severity)


def _proposal(payload: Mapping[str, object]) -> _Draft:
    if _text(payload, "message_id"):
        return _Draft(
            "Nuevo mensaje en tu propuesta",
            "Tienes un nuevo mensaje en el hilo de la propuesta.",
            "Nuevo mensaje en tu propuesta",
            "Acciones UD: tienes un nuevo mensaje en una propuesta.",
        )
    status = _text(payload, "status")
    variants: dict[str, tuple[str, str, Severity]] = {
        "sent": ("Propuesta recibida", "Recibiste una nueva propuesta de inversión.", "info"),
        "accepted": ("Propuesta aceptada", "El inversionista aceptó la propuesta.", "success"),
        "rejected": ("Propuesta rechazada", "El inversionista rechazó la propuesta.", "warning"),
        "withdrawn": ("Propuesta retirada", "El comisionista retiró la propuesta.", "warning"),
        "approved": ("Propuesta aprobada", "El comisionista aprobó la propuesta.", "success"),
        "declined_by_broker": (
            "Propuesta rechazada",
            "El comisionista rechazó la propuesta.",
            "warning",
        ),
        "conversion_failed": (
            "No se pudo crear la orden",
            "La propuesta no pudo convertirse en una orden.",
            "error",
        ),
        "expired": ("Propuesta expirada", "La propuesta expiró sin aceptarse.", "warning"),
    }
    title, body, severity = variants.get(
        status,
        ("Actualización de propuesta", "Tu propuesta tuvo una actualización.", "info"),
    )
    return _Draft(title, body, title, body, severity)


def _generic(payload: Mapping[str, object]) -> _Draft:
    del payload
    return _Draft(
        title="Aviso de Acciones UD",
        body="Tienes una actualización en tu cuenta.",
        subject="Aviso de Acciones UD",
        sms="Acciones UD: tienes una actualización en tu cuenta.",
    )


_BUILDERS: dict[str, Callable[[Mapping[str, object]], _Draft]] = {
    "admin_announcement": _admin,
    "price_changes": _price,
    "order_executions": _order_execution,
    "order_updates": _order_update,
    "market_open": _market_open,
    "market_close": _market_close,
    "market_schedule_changes": _schedule_change,
    "balance_changes": _balance,
    "daily_summary": _daily_summary,
    "broker_link_updates": _broker_link,
    "proposal_updates": _proposal,
}
