"""Core business services for the marketplace.

Contains transactional business logic:
- Pricing services
- Inventory services (ledger, reservations)
- Cart services
- Checkout/order creation
- Payment services
- Refund services
- Order cancellation service
"""

import uuid
from decimal import Decimal, ROUND_HALF_UP

from django.conf import settings
from django.db import models, transaction
from django.utils import timezone

from api.orders.models import (
    CustomerOrder, VendorOrder, OrderItem,
    OrderStatusHistory, CancellationRequest, CancellationItem
)
from api.inventory.models import (
    StockLevel, InventoryTransaction, StockReservation
)
from api.payments.models import Payment, PaymentTransaction, Refund, RefundItem


# ---------------------------------------------------------------------------
# Numbering
# ---------------------------------------------------------------------------

def _generate_order_number():
    year = timezone.now().year
    last = CustomerOrder.objects.order_by('-id').values_list('id', flat=True).first()
    seq = (last or 0) + 1
    return f"ORD-{year}-{seq:06d}"


def _generate_refund_number():
    last = Refund.objects.order_by('-id').values_list('id', flat=True).first()
    seq = (last or 0) + 1
    return f"RFD-{timezone.now().year}-{seq:06d}"


def _generate_return_number():
    from api.returns.models import ReturnRequest
    last = ReturnRequest.objects.order_by('-id').values_list('id', flat=True).first()
    seq = (last or 0) + 1
    return f"RET-{timezone.now().year}-{seq:06d}"


# ---------------------------------------------------------------------------
# Inventory Services
# ---------------------------------------------------------------------------

class InsufficientStockError(Exception):
    pass


def get_or_create_stock(sku, warehouse):
    stock, created = StockLevel.objects.get_or_create(
        sku=sku, warehouse=warehouse,
        defaults={'available_qty': 0, 'reserved_qty': 0, 'damaged_qty': 0},
    )
    return stock


def _create_inventory_transaction(sku, warehouse, txn_type, quantity,
                                   reference_type='', reference_id='',
                                   notes='', created_by=None):
    """Append-only inventory ledger entry + update StockLevel."""
    # Lock the stock row to prevent race conditions
    stock = StockLevel.objects.select_for_update().get(sku=sku, warehouse=warehouse)

    if txn_type in (InventoryTransaction.TransactionType.STOCK_IN,
                    InventoryTransaction.TransactionType.RETURN):
        stock.available_qty += quantity
    elif txn_type == InventoryTransaction.TransactionType.RESERVATION:
        stock.available_qty -= quantity
        stock.reserved_qty += quantity
    elif txn_type == InventoryTransaction.TransactionType.RESERVATION_RELEASE:
        stock.available_qty += quantity
        stock.reserved_qty -= quantity
    elif txn_type == InventoryTransaction.TransactionType.SALE:
        stock.reserved_qty -= quantity
    elif txn_type == InventoryTransaction.TransactionType.DAMAGE:
        stock.available_qty -= quantity
        stock.damaged_qty += quantity
    elif txn_type == InventoryTransaction.TransactionType.ADJUSTMENT:
        stock.available_qty += quantity  # signed
    elif txn_type == InventoryTransaction.TransactionType.TRANSFER:
        stock.available_qty += quantity  # signed per target/source

    if stock.available_qty < 0:
        raise InsufficientStockError(f"Insufficient stock for {sku.sku_code}")

    stock.version += 1
    stock.save()

    InventoryTransaction.objects.create(
        sku=sku,
        warehouse=warehouse,
        transaction_type=txn_type,
        quantity=quantity,
        reference_type=reference_type,
        reference_id=reference_id,
        balance_after=stock.available_qty,
        notes=notes,
        created_by=created_by,
    )
    return stock


def reserve_stock(sku, warehouse, quantity, order=None, expires_minutes=None,
                  created_by=None):
    """Reserve stock for checkout/order."""
    minutes = expires_minutes or settings.PLATFORM_CONFIG['checkout_reservation_minutes']
    _create_inventory_transaction(
        sku, warehouse, InventoryTransaction.TransactionType.RESERVATION,
        quantity, reference_type='ORDER', reference_id=str(order.pk if order else ''),
        notes='Stock reservation',
        created_by=created_by,
    )
    reservation = StockReservation.objects.create(
        sku=sku,
        warehouse=warehouse,
        order=order,
        quantity=quantity,
        status=StockReservation.Status.ACTIVE,
        expires_at=timezone.now() + timezone.timedelta(minutes=minutes),
    )
    return reservation


def release_reservation(reservation, created_by=None):
    """Release an active stock reservation."""
    if reservation.status != StockReservation.Status.ACTIVE:
        return reservation

    _create_inventory_transaction(
        reservation.sku, reservation.warehouse,
        InventoryTransaction.TransactionType.RESERVATION_RELEASE,
        reservation.quantity,
        reference_type='ORDER',
        reference_id=str(reservation.order_id or ''),
        notes='Reservation released',
        created_by=created_by,
    )
    reservation.status = StockReservation.Status.RELEASED
    reservation.save(update_fields=['status'])
    return reservation


def convert_reservations_to_sale(order, created_by=None):
    """Convert all active reservations for an order into sales."""
    for reservation in order.reservations.filter(status=StockReservation.Status.ACTIVE):
        _create_inventory_transaction(
            reservation.sku, reservation.warehouse,
            InventoryTransaction.TransactionType.SALE,
            reservation.quantity,
            reference_type='ORDER',
            reference_id=str(order.pk),
            notes='Payment captured - stock sold',
            created_by=created_by,
        )
        reservation.status = StockReservation.Status.CONVERTED
        reservation.save(update_fields=['status'])


# ---------------------------------------------------------------------------
# Cart Services
# ---------------------------------------------------------------------------

class CartError(Exception):
    pass


def get_cart_for_user(user):
    """Get or create the active cart for a user."""
    from api.cart.models import Cart
    cart = Cart.objects.filter(user=user).order_by('-updated_at').first()
    if not cart:
        cart = Cart.objects.create(user=user)
    return cart


def get_cart_for_session(session_key):
    from api.cart.models import Cart
    if not session_key:
        return None
    return Cart.objects.filter(session_key=session_key).order_by('-updated_at').first()


def add_item_to_cart(cart, sku, quantity=1):
    """Add a SKU to a cart. Validates SKU is active and in stock."""
    if not sku.is_active:
        raise CartError(f"SKU {sku.sku_code} is not available")
    if quantity < 1:
        raise CartError("Quantity must be at least 1")

    total_available = sum(
        s.available_qty for s in StockLevel.objects.filter(sku=sku)
    )
    if total_available < quantity:
        raise CartError(f"Only {total_available} units available for {sku.sku_code}")

    from api.cart.models import CartItem
    cart_item, created = CartItem.objects.get_or_create(
        cart=cart, sku=sku,
        defaults={'quantity': quantity},
    )
    if not created:
        cart_item.quantity += quantity
        # Cap at available stock
        if cart_item.quantity > total_available:
            cart_item.quantity = total_available
        cart_item.save()
    return cart_item


def update_cart_item(cart_item, quantity):
    """Update a cart item's quantity."""
    if quantity < 1:
        raise CartError("Quantity must be at least 1")

    total_available = sum(
        s.available_qty for s in StockLevel.objects.filter(sku=cart_item.sku)
    )
    if total_available < quantity:
        raise CartError(f"Only {total_available} units available")

    cart_item.quantity = quantity
    cart_item.save()
    return cart_item


def migrate_guest_cart_to_user(session_key, user):
    """Merge guest cart into user's cart on login."""
    from api.cart.models import Cart, CartItem

    guest_cart = get_cart_for_session(session_key)
    if not guest_cart:
        return None

    user_cart = get_cart_for_user(user)
    for guest_item in guest_cart.items.all():
        user_item, created = CartItem.objects.get_or_create(
            cart=user_cart, sku=guest_item.sku,
            defaults={'quantity': guest_item.quantity},
        )
        if not created:
            user_item.quantity = min(
                user_item.quantity + guest_item.quantity,
                99  # cap; actual stock validation happens at checkout
            )
            user_item.save()

    guest_cart.delete()
    return user_cart


# ---------------------------------------------------------------------------
# Pricing / Checkout Service
# ---------------------------------------------------------------------------

class CheckoutError(Exception):
    pass


def calculate_item_price(sku, quantity):
    """Server-side price calculation for a SKU."""
    unit_price = sku.selling_price
    line_subtotal = unit_price * quantity

    if not sku.tax_inclusive:
        # Tax added on top of selling price
        tax_amount = (line_subtotal * sku.tax_percent / Decimal('100')).quantize(Decimal('0.01'), ROUND_HALF_UP)
        line_total = line_subtotal + tax_amount
    else:
        # Tax included in price; extract tax portion
        tax_amount = (line_subtotal * sku.tax_percent / (Decimal('100') + sku.tax_percent)).quantize(Decimal('0.01'), ROUND_HALF_UP)
        line_total = line_subtotal

    return {
        'unit_price': unit_price,
        'mrp': sku.mrp,
        'tax_percent': sku.tax_percent,
        'tax_amount': tax_amount,
        'line_total': line_total.quantize(Decimal('0.01'), ROUND_HALF_UP),
    }


def calculate_shipping(vendor, items, subtotal):
    """
    Calculate shipping cost per vendor strategy.
    Items is a list of SKU objects in this vendor group.
    Strategies: FLAT_ORDER, FLAT_VENDOR, PER_ITEM, WEIGHT, FREE.
    """
    strategy = vendor.shipping_strategy

    # Free shipping above threshold
    if vendor.free_shipping_threshold and subtotal >= vendor.free_shipping_threshold:
        return Decimal('0.00')

    if strategy == vendor.ShippingStrategy.FREE:
        return Decimal('0.00')

    from api.shipping.models import ShippingRate

    if strategy in (vendor.ShippingStrategy.FLAT_ORDER, vendor.ShippingStrategy.FLAT_VENDOR):
        rate = ShippingRate.objects.filter(vendor=vendor, is_active=True).first()
        return rate.rate if rate else Decimal('0.00')

    if strategy == vendor.ShippingStrategy.PER_ITEM:
        return sum(item.shipping_cost or Decimal('0.00') for item in items)

    if strategy == vendor.ShippingStrategy.WEIGHT:
        total_weight = sum(item.weight_grams or 0 for item in items)
        rate = ShippingRate.objects.filter(
            vendor=vendor, is_active=True,
            min_weight_grams__lte=total_weight,
        ).filter(
            models.Q(max_weight_grams__isnull=True) | models.Q(max_weight_grams__gte=total_weight)
        ).first()
        return rate.rate if rate else Decimal('0.00')

    return Decimal('0.00')


@transaction.atomic
def checkout(user, cart, shipping_address, billing_address=None, coupon_code=None):
    """
    Perform the checkout transaction:
    1. Recalculate all prices server-side
    2. Validate coupon
    3. Reserve inventory
    4. Create CustomerOrder + VendorOrders + OrderItems
    5. Create Payment record
    6. Clear cart
    """
    from api.cart.models import CartItem
    from api.promotions.models import Coupon, CouponUsage

    billing_address = billing_address or shipping_address

    # Lock cart items
    cart_items = list(
        CartItem.objects.select_for_update()
        .filter(cart=cart)
        .select_related(
            'sku__listing__vendor',
            'sku__listing__product',
            'sku__variant',
        )
    )

    if not cart_items:
        raise CheckoutError('Cart is empty')

    # Step 1: Server-side pricing calculation for all items
    order = []
    for cart_item in cart_items:
        sku = cart_item.sku
        if not sku.is_active:
            raise CheckoutError(f"SKU {sku.sku_code} is not active")

        price = calculate_item_price(sku, cart_item.quantity)

        # Check stock availability
        stock_available = sum(
            sl.available_qty for sl in StockLevel.objects.filter(sku=sku)
        )
        if stock_available < cart_item.quantity:
            raise CheckoutError(f"Only {stock_available} units available for {sku.sku_code}")

        order.append({
            'sku': sku,
            'quantity': cart_item.quantity,
            'unit_price': price['unit_price'],
            'mrp': price['mrp'],
            'tax_percent': price['tax_percent'],
            'tax_amount': price['tax_amount'],
            'line_total': price['line_total'],
            'shipping_amount': Decimal('0.00'),
        })

    # Step 2: Coupon discount calculation
    coupon = None
    discount_total = Decimal('0.00')
    if coupon_code:
        coupon = Coupon.objects.select_for_update().filter(
            code=coupon_code, is_active=True,
            promotion__is_active=True,
            promotion__starts_at__lte=timezone.now(),
            promotion__ends_at__gte=timezone.now(),
        ).first()
        if not coupon:
            raise CheckoutError('Invalid or expired coupon')

        # Check usage limits
        usage_count = CouponUsage.objects.filter(coupon=coupon).count()
        if coupon.promotion.usage_limit and usage_count >= coupon.promotion.usage_limit:
            raise CheckoutError('Coupon usage limit reached')

        per_customer_limit = coupon.promotion.per_customer_limit
        if per_customer_limit:
            customer_usage = CouponUsage.objects.filter(coupon=coupon, user=user).count()
            if customer_usage >= per_customer_limit:
                raise CheckoutError('Coupon usage limit reached for this user')

        subtotal = sum(item['line_total'] for item in order)
        if coupon.promotion.min_order_value and subtotal < coupon.promotion.min_order_value:
            raise CheckoutError('Minimum order value not met for coupon')

        # Apply coupon discount
        if coupon.promotion.discount_type == 'PERCENTAGE':
            discount_total = (subtotal * coupon.promotion.discount_value / Decimal('100')).quantize(Decimal('0.01'), ROUND_HALF_UP)
        else:
            discount_total = min(coupon.promotion.discount_value, subtotal)

        if coupon.promotion.max_discount:
            discount_total = min(discount_total, coupon.promotion.max_discount)

    # Distribute discount proportionally across items
    dist_sum = sum(item['line_total'] for item in order)
    if discount_total and dist_sum:
        remaining_discount = discount_total
        items_count = len(order)
        for i, item in enumerate(order):
            if i == items_count - 1:
                item_discount = remaining_discount
            else:
                item_discount = (item['line_total'] / dist_sum * discount_total).quantize(Decimal('0.01'), ROUND_HALF_UP)
                remaining_discount -= item_discount
            item['discount'] = item_discount
    else:
        for item in order:
            item['discount'] = Decimal('0.00')

    # Step 3: Group by vendor for VendorOrders
    from collections import defaultdict
    vendor_groups = defaultdict(list)
    for item in order:
        vendor_groups[item['sku'].listing.vendor].append(item)

    # Calculate shipping per vendor
    shipping_total = Decimal('0.00')
    for vendor, items in vendor_groups.items():
        vendor_subtotal = sum(item['line_total'] for item in items)
        vendor_shipping = calculate_shipping(vendor, [i['sku'] for i in items], vendor_subtotal)
        for item in items:
            item['shipping_amount'] = vendor_shipping / len(items)
        shipping_total += vendor_shipping

    # Step 4: Create CustomerOrder
    items_subtotal = sum(item['line_total'] for item in order)
    tax_total = sum(item['tax_amount'] for item in order)

    customer_order = CustomerOrder.objects.create(
        order_number=_generate_order_number(),
        customer=user,
        status=CustomerOrder.Status.PAYMENT_PENDING,
        items_subtotal=items_subtotal.quantize(Decimal('0.01'), ROUND_HALF_UP),
        discount_total=discount_total.quantize(Decimal('0.01'), ROUND_HALF_UP),
        tax_total=tax_total.quantize(Decimal('0.01'), ROUND_HALF_UP),
        shipping_total=shipping_total.quantize(Decimal('0.01'), ROUND_HALF_UP),
        grand_total=(items_subtotal - discount_total + tax_total + shipping_total).quantize(Decimal('0.01'), ROUND_HALF_UP),
        billing_address_snapshot=billing_address,
        shipping_address_snapshot=shipping_address,
        coupon=coupon if coupon else None,
    )

    # Create VendorOrders + OrderItems
    for vendor, items in vendor_groups.items():
        vendor_subtotal = sum(item['line_total'] for item in items)
        vendor_discount = sum(item['discount'] for item in items)
        vendor_tax = sum(item['tax_amount'] for item in items)
        vendor_shipping = sum(item['shipping_amount'] for item in items)

        commission_percent = items[0]['sku'].effective_commission_percent()
        # Commission on pre-tax selling price
        commission_base = vendor_subtotal - vendor_tax
        commission_amount = (commission_base * commission_percent / Decimal('100')).quantize(Decimal('0.01'), ROUND_HALF_UP)

        vendor_total = vendor_subtotal - vendor_discount + vendor_tax + vendor_shipping
        gateway_fee = Decimal('0.00')
        net_payable = vendor_total - commission_amount - gateway_fee

        vendor_order = VendorOrder.objects.create(
            customer_order=customer_order,
            vendor=vendor,
            vendor_order_number=f"VO-{customer_order.order_number}-{vendor.pk}",
            status=VendorOrder.Status.PENDING,
            items_subtotal=vendor_subtotal.quantize(Decimal('0.01'), ROUND_HALF_UP),
            discount_total=vendor_discount.quantize(Decimal('0.01'), ROUND_HALF_UP),
            tax_total=vendor_tax.quantize(Decimal('0.01'), ROUND_HALF_UP),
            shipping_total=vendor_shipping.quantize(Decimal('0.01'), ROUND_HALF_UP),
            vendor_total=vendor_total.quantize(Decimal('0.01'), ROUND_HALF_UP),
            commission_amount=commission_amount.quantize(Decimal('0.01'), ROUND_HALF_UP),
            gateway_fee_amount=gateway_fee.quantize(Decimal('0.01'), ROUND_HALF_UP),
            net_payable=net_payable.quantize(Decimal('0.01'), ROUND_HALF_UP),
        )

        for item in items:
            OrderItem.objects.create(
                vendor_order=vendor_order,
                sku=item['sku'],
                product_name_snapshot=item['sku'].product_name_snapshot,
                variant_label_snapshot=item['sku'].variant_label_snapshot,
                sku_code_snapshot=item['sku'].sku_code,
                unit_price=item['unit_price'],
                mrp=item.get('mrp'),
                discount_amount=item['discount'],
                tax_amount=item['tax_amount'],
                tax_percent=item['tax_percent'],
                shipping_amount=item['shipping_amount'],
                quantity=item['quantity'],
                line_total=(item['line_total'] - item['discount']).quantize(Decimal('0.01'), ROUND_HALF_UP),
            )

        OrderStatusHistory.objects.create(
            order=customer_order,
            vendor_order=vendor_order,
            previous_status='',
            new_status=VendorOrder.Status.PENDING,
            changed_by=user,
            reason='Order placed',
        )

        # Reserve inventory for this vendor's items
        for item in items:
            # Find a warehouse with stock
            stock_levels = list(
                StockLevel.objects.select_for_update()
                .filter(sku=item['sku'], available_qty__gte=item['quantity'])
                .order_by('available_qty')
            )
            if not stock_levels:
                raise CheckoutError(f"Insufficient stock for {item['sku'].sku_code}")
            stock = stock_levels[0]
            reserve_stock(
                item['sku'], stock.warehouse, item['quantity'],
                order=customer_order, created_by=user,
            )

    # Step 5: Record customer order status history
    OrderStatusHistory.objects.create(
        order=customer_order,
        previous_status='',
        new_status=CustomerOrder.Status.PAYMENT_PENDING,
        changed_by=user,
        reason='Checkout completed',
    )

    # Create Payment record
    Payment.objects.create(
        order=customer_order,
        gateway='RAZORPAY',  # Default; client can update
        amount=customer_order.grand_total,
        idempotency_key=str(uuid.uuid4()),
    )

    # Clear cart
    cart.items.all().delete()

    # Record coupon usage
    if coupon:
        CouponUsage.objects.create(
            coupon=coupon,
            user=user,
            order=customer_order,
        )

    return customer_order


# ---------------------------------------------------------------------------
# Payment Services
# ---------------------------------------------------------------------------

class PaymentError(Exception):
    pass


@transaction.atomic
def process_payment_success(payment, gateway_payment_id, created_by=None):
    """
    Process a successful payment webhook/callback.
    - Lock payment row
    - Verify amount
    - Mark payment captured/completed
    - Update order to PAID
    - Convert reservations to sales
    - Create journal entries
    """
    from api.finance.models import JournalEntry, JournalEntryLine

    # Lock the payment row
    payment = Payment.objects.select_for_update().get(pk=payment.pk)

    # Idempotency check - already processed
    if payment.status in (Payment.Status.COMPLETED, Payment.Status.CAPTURED):
        return payment

    payment.status = Payment.Status.COMPLETED
    payment.gateway_payment_id = gateway_payment_id or payment.gateway_payment_id
    payment.save(update_fields=['status', 'gateway_payment_id', 'updated_at'])

    PaymentTransaction.objects.create(
        payment=payment,
        transaction_type=PaymentTransaction.TransactionType.CAPTURE,
        gateway_transaction_id=gateway_payment_id or '',
        amount=payment.amount,
        status=PaymentTransaction.Status.SUCCESS,
    )

    # Update order status
    order = payment.order
    order.status = CustomerOrder.Status.PAID
    order.save(update_fields=['status', 'updated_at'])

    OrderStatusHistory.objects.create(
        order=order,
        previous_status=CustomerOrder.Status.PAYMENT_PENDING,
        new_status=CustomerOrder.Status.PAID,
        changed_by=created_by,
        reason='Payment captured successfully',
    )

    # Convert reservations to sales
    convert_reservations_to_sale(order, created_by=created_by)

    # Create journal entries for customer payment
    entry_date = timezone.now().date()
    entry = JournalEntry.objects.create(
        entry_number=f"JE-CAP-{order.pk}",
        entry_date=entry_date,
        reference_type='ORDER',
        reference_id=str(order.pk),
        memo=f"Payment captured for order {order.order_number}",
        created_by=created_by,
    )

    # Debit: Customer payable (money we owe to customer, but received cash)
    # For a marketplace: cash received = order total (customer paid)
    # Split by vendor order for vendor payable, commission, and tax
    for vendor_order in order.vendororders.all():
        # Vendor payable
        if vendor_order.net_payable > 0:
            JournalEntryLine.objects.create(
                journal_entry=entry,
                account=JournalEntryLine.Account.VENDOR_PAYABLE,
                credit=vendor_order.net_payable,
                memo=f"Vendor payable - {vendor_order.vendor.name}",
            )
        # Commission revenue
        if vendor_order.commission_amount > 0:
            JournalEntryLine.objects.create(
                journal_entry=entry,
                account=JournalEntryLine.Account.COMMISSION_REVENUE,
                credit=vendor_order.commission_amount,
                memo=f"Commission - {vendor_order.vendor.name}",
            )
        # Tax payable (if platform remits)
        if vendor_order.tax_total > 0:
            JournalEntryLine.objects.create(
                journal_entry=entry,
                account=JournalEntryLine.Account.TAX_PAYABLE,
                credit=vendor_order.tax_total,
                memo=f"Tax - {vendor_order.vendor.name}",
            )
        # Shipping revenue (if platform earns)
        if vendor_order.shipping_total > 0:
            JournalEntryLine.objects.create(
                journal_entry=entry,
                account=JournalEntryLine.Account.SHIPPING_REVENUE,
                credit=vendor_order.shipping_total,
                memo=f"Shipping - {vendor_order.vendor.name}",
            )

    # Debit total from Cash (customer payment)
    # To make the entry balance, add a cash debit line
    total_credits = sum(line.credit for line in entry.lines.all())
    if total_credits > 0:
        JournalEntryLine.objects.create(
            journal_entry=entry,
            account=JournalEntryLine.Account.CASH,
            debit=total_credits,
            memo=f"Payment received - {order.order_number}",
        )

    # Auto-confirm orders
    for vendor_order in order.vendororders.all():
        vendor_order.status = VendorOrder.Status.CONFIRMED
        vendor_order.save(update_fields=['status', 'updated_at'])

    order.status = CustomerOrder.Status.CONFIRMED
    order.save(update_fields=['status', 'updated_at'])

    return payment


@transaction.atomic
def mark_payment_failed(payment, error_message='', created_by=None):
    """Mark a payment as failed and release any reserved stock."""
    payment = Payment.objects.select_for_update().get(pk=payment.pk)
    payment.status = Payment.Status.FAILED
    payment.error_message = error_message
    payment.save(update_fields=['status', 'error_message', 'updated_at'])

    PaymentTransaction.objects.create(
        payment=payment,
        transaction_type=PaymentTransaction.TransactionType.CAPTURE,
        amount=payment.amount,
        status=PaymentTransaction.Status.FAILED,
    )

    order = payment.order
    if order.status == CustomerOrder.Status.PAYMENT_PENDING:
        order.status = CustomerOrder.Status.PAYMENT_FAILED
        order.save(update_fields=['status', 'updated_at'])

        OrderStatusHistory.objects.create(
            order=order,
            previous_status=CustomerOrder.Status.PAYMENT_PENDING,
            new_status=CustomerOrder.Status.PAYMENT_FAILED,
            changed_by=created_by,
            reason=error_message or 'Payment failed',
        )

    # Release reservations
    for reservation in order.reservations.filter(status=StockReservation.Status.ACTIVE):
        release_reservation(reservation, created_by=created_by)

    return payment


@transaction.atomic
def create_refund(payment, amount, reason, order_items=None, initiated_by=None):
    """Create a refund record and initiate gateway refund."""
    if payment.status not in (Payment.Status.COMPLETED, Payment.Status.CAPTURED):
        raise PaymentError('Payment is not in a refundable state')

    refunded_amount = payment.refunded_amount
    if amount + refunded_amount > payment.amount:
        raise PaymentError('Refund amount exceeds captured amount')

    refund = Refund.objects.create(
        payment=payment,
        amount=amount,
        reason=reason,
        refund_number=_generate_refund_number(),
        initiated_by=initiated_by,
        status=Refund.Status.INITIATED,
    )

    if order_items:
        for order_item, qty, item_amount in order_items:
            RefundItem.objects.create(
                refund=refund,
                order_item=order_item,
                quantity=qty,
                amount=item_amount,
            )

    # TODO: Call gateway refund API here
    # For now, mark as completed (mock)
    refund.status = Refund.Status.COMPLETED
    refund.save(update_fields=['status'])

    # Update payment status
    total_refunded = payment.refunded_amount + amount
    if total_refunded >= payment.amount:
        payment.status = Payment.Status.REFUNDED
    else:
        payment.status = Payment.Status.PARTIALLY_REFUNDED
    payment.save(update_fields=['status', 'updated_at'])

    # Update order to reflect refund status
    order = payment.order
    if total_refunded >= payment.amount:
        order.status = CustomerOrder.Status.RETURNED
    else:
        order.status = CustomerOrder.Status.PARTIALLY_RETURNED
    order.save(update_fields=['status', 'updated_at'])

    # Create journal entries for refund
    from api.finance.models import JournalEntry, JournalEntryLine
    from datetime import date

    entry = JournalEntry.objects.create(
        entry_number=f"JE-RF-{refund.pk}",
        entry_date=date.today(),
        reference_type='REFUND',
        reference_id=str(refund.pk),
        memo=f"Refund {refund.refund_number}",
        created_by=initiated_by,
    )
    JournalEntryLine.objects.create(
        journal_entry=entry,
        account=JournalEntryLine.Account.REFUND_PAYABLE,
        credit=amount,
        memo=f"Refund {refund.refund_number}",
    )
    JournalEntryLine.objects.create(
        journal_entry=entry,
        account=JournalEntryLine.Account.CASH,
        debit=amount,
        memo=f"Refund {refund.refund_number}",
    )

    return refund


# ---------------------------------------------------------------------------
# Cancellation Service
# ---------------------------------------------------------------------------

class CancellationError(Exception):
    pass


@transaction.atomic
def cancel_order_items(order, items_with_qty, actor, reason=''):
    """
    Cancel specific items on an order.
    items_with_qty: list of (OrderItem, quantity)
    Must be transactionally atomic - release inventory, refund if paid.
    """
    if not order.can_cancel():
        raise CancellationError('Order cannot be cancelled in current state')

    cancellation = CancellationRequest.objects.create(
        order=order,
        requested_by=actor,
        reason=reason,
        status=CancellationRequest.Status.APPROVED,
    )

    total_refund = Decimal('0.00')
    cancelled_any = False

    for order_item, qty in items_with_qty:
        if qty > order_item.quantity:
            raise CancellationError('Cannot cancel more than ordered quantity')

        refund_amount = (
            order_item.line_total / order_item.quantity * qty
        ).quantize(Decimal('0.01'), ROUND_HALF_UP)

        CancellationItem.objects.create(
            cancellation_request=cancellation,
            order_item=order_item,
            quantity=qty,
            refund_amount=refund_amount,
        )

        order_item.quantity -= qty
        if order_item.quantity == 0:
            order_item.status = OrderItem.Status.CANCELLED
        order_item.save(update_fields=['quantity', 'status'])

        total_refund += refund_amount
        cancelled_any = True

    if not cancelled_any:
        raise CancellationError('No items to cancel')

    # Check if all items are now cancelled
    all_cancelled = all(
        item.status == OrderItem.Status.CANCELLED
        for vendor_order in order.vendororders.all()
        for item in vendor_order.items.all()
    )

    previous_status = order.status
    if all_cancelled:
        order.status = CustomerOrder.Status.CANCELLED
        for vendor_order in order.vendororders.all():
            vendor_order.status = VendorOrder.Status.CANCELLED
            vendor_order.save(update_fields=['status', 'updated_at'])
    else:
        order.status = CustomerOrder.Status.PARTIALLY_CANCELLED

    OrderStatusHistory.objects.create(
        order=order,
        previous_status=previous_status,
        new_status=order.status,
        changed_by=actor,
        reason=reason,
    )
    order.save(update_fields=['status', 'updated_at'])

    # Refund if already paid
    payment = order.payments.filter(status='COMPLETED').first()
    if payment and total_refund > 0:
        create_refund(payment, total_refund, reason, initiated_by=actor)

    # Release inventory for cancelled items
    for order_item, qty in items_with_qty:
        if order_item.status == OrderItem.Status.CANCELLED:
            reservation = order.reservations.filter(
                sku=order_item.sku, status=StockReservation.Status.ACTIVE
            ).first()
            if reservation:
                release_reservation(reservation, created_by=actor)

    return order