"""Fonnte integration for sending paid-order receipts."""

from datetime import datetime, timedelta, timezone
import json
import logging
import re
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from flask import current_app
from sqlalchemy import or_, update

from app.extensions import db
from app.models.order import Order


logger = logging.getLogger(__name__)


class WhatsAppDeliveryError(Exception):
    """Raised when a configured WhatsApp provider cannot accept a receipt."""


def send_whatsapp_receipt(order: Order) -> None:
    """Send an order receipt to the buyer using the configured Fonnte account."""
    token = current_app.config.get('FONNTE_TOKEN')
    if not token:
        raise WhatsAppDeliveryError('FONNTE_TOKEN is not configured.')

    target = _normalize_phone(order.phone)
    item_lines = [
        f"- {item.product.name if item.product else 'Produk'} x {item.quantity}: "
        f"Rp {int(item.subtotal):,}".replace(',', '.')
        for item in order.items
    ]
    message = '\n'.join([
        f'Struk pembayaran pesanan #{order.id}',
        *item_lines,
        f'Total bayar: Rp {int(order.total_amount):,}'.replace(',', '.'),
        'Status: LUNAS',
    ])
    request = Request(
        current_app.config['FONNTE_API_URL'],
        data=urlencode({'target': target, 'message': message}).encode('utf-8'),
        headers={
            'Authorization': token,
            'Content-Type': 'application/x-www-form-urlencoded',
            'Accept': 'application/json',
        },
        method='POST',
    )

    try:
        with urlopen(request, timeout=10) as response:
            result = response.read().decode('utf-8')
    except HTTPError as exc:
        logger.warning('Fonnte send request returned HTTP %s.', exc.code)
        raise WhatsAppDeliveryError('Fonnte rejected the receipt message.') from exc
    except (URLError, TimeoutError, OSError) as exc:
        logger.warning('Fonnte send request could not be completed: %s', exc)
        raise WhatsAppDeliveryError('Fonnte is temporarily unavailable.') from exc

    try:
        response_data = json.loads(result)
    except json.JSONDecodeError as exc:
        raise WhatsAppDeliveryError('Fonnte returned an invalid response.') from exc
    if not isinstance(response_data, dict) or response_data.get('status') is not True:
        logger.warning('Fonnte returned an unsuccessful receipt response.')
        raise WhatsAppDeliveryError('Fonnte did not accept the receipt message.')


def deliver_whatsapp_receipt(order_id: int) -> bool:
    """Claim, send, and record a receipt once; failed attempts remain retryable."""
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    claim = db.session.execute(
        update(Order)
        .where(
            Order.id == order_id,
            Order.payment_status == Order.PAYMENT_PAID,
            Order.whatsapp_receipt_sent_at.is_(None),
            or_(
                Order.whatsapp_receipt_claimed_at.is_(None),
                Order.whatsapp_receipt_claimed_at < now - timedelta(minutes=5),
            ),
        )
        .values(whatsapp_receipt_claimed_at=now)
        .execution_options(synchronize_session=False)
    )
    db.session.commit()
    if claim.rowcount != 1:
        return False

    order = db.session.get(Order, order_id, populate_existing=True)
    try:
        send_whatsapp_receipt(order)
    except WhatsAppDeliveryError:
        db.session.execute(
            update(Order)
            .where(
                Order.id == order_id,
                Order.whatsapp_receipt_claimed_at == now,
                Order.whatsapp_receipt_sent_at.is_(None),
            )
            .values(whatsapp_receipt_claimed_at=None)
        )
        db.session.commit()
        raise

    db.session.execute(
        update(Order)
        .where(
            Order.id == order_id,
            Order.whatsapp_receipt_claimed_at == now,
            Order.whatsapp_receipt_sent_at.is_(None),
        )
        .values(
            whatsapp_receipt_sent_at=datetime.now(timezone.utc).replace(tzinfo=None),
            whatsapp_receipt_claimed_at=None,
        )
    )
    db.session.commit()
    return True


def _normalize_phone(phone: str | None) -> str:
    digits = re.sub(r'\D', '', phone or '')
    if digits.startswith('00'):
        digits = digits[2:]
    elif digits.startswith('0'):
        digits = f'62{digits[1:]}'
    elif digits.startswith('8'):
        digits = f'62{digits}'
    if not 8 <= len(digits) <= 15:
        raise WhatsAppDeliveryError('Buyer phone number is invalid for WhatsApp delivery.')
    return digits
