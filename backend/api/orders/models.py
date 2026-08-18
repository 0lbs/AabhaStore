from django.db import models


class CustomerOrder(models.Model):
    """Customer-level order containing items from potentially multiple vendors."""

    class Status(models.TextChoices):
        CREATED = 'CREATED', 'Created'
        PAYMENT_PENDING = 'PAYMENT_PENDING', 'Payment Pending'
        PAYMENT_FAILED = 'PAYMENT_FAILED', 'Payment Failed'
        PAID = 'PAID', 'Paid'
        CONFIRMED = 'CONFIRMED', 'Confirmed'
        PROCESSING = 'PROCESSING', 'Processing'
        SHIPPED = 'SHIPPED', 'Shipped'
        DELIVERED = 'DELIVERED', 'Delivered'
        COMPLETED = 'COMPLETED', 'Completed'
        CANCELLED = 'CANCELLED', 'Cancelled'
        PARTIALLY_CANCELLED = 'PARTIALLY_CANCELLED', 'Partially Cancelled'
        RETURN_REQUESTED = 'RETURN_REQUESTED', 'Return Requested'
        PARTIALLY_RETURNED = 'PARTIALLY_RETURNED', 'Partially Returned'
        RETURNED = 'RETURNED', 'Returned'

    order_number = models.CharField(max_length=30, unique=True)
    customer = models.ForeignKey('accounts.User', on_delete=models.PROTECT, related_name='orders')
    status = models.CharField(max_length=30, choices=Status.choices, default=Status.CREATED)
    currency = models.CharField(max_length=3, default='INR')

    items_subtotal = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    discount_total = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    tax_total = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    shipping_total = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    grand_total = models.DecimalField(max_digits=12, decimal_places=2, default=0)

    billing_address_snapshot = models.JSONField(default=dict)
    shipping_address_snapshot = models.JSONField(default=dict)

    coupon = models.ForeignKey(
        'promotions.Coupon', on_delete=models.SET_NULL,
        null=True, blank=True, related_name='orders'
    )
    placed_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'orders_customer_order'
        ordering = ['-placed_at']
        indexes = [
            models.Index(fields=['customer', 'placed_at']),
            models.Index(fields=['status', 'placed_at']),
        ]

    def __str__(self):
        return self.order_number

    @property
    def vendor_orders(self):
        return self.vendororders.all()

    def can_cancel(self):
        return self.status in (
            self.Status.CREATED,
            self.Status.PAYMENT_PENDING,
            self.Status.PAYMENT_FAILED,
            self.Status.PAID,
            self.Status.CONFIRMED,
        )

    def can_request_return(self):
        return self.status in (self.Status.DELIVERED, self.Status.COMPLETED)


class VendorOrder(models.Model):
    """Per-vendor sub-order."""

    class Status(models.TextChoices):
        PENDING = 'PENDING', 'Pending'
        CONFIRMED = 'CONFIRMED', 'Confirmed'
        PROCESSING = 'PROCESSING', 'Processing'
        SHIPPED = 'SHIPPED', 'Shipped'
        DELIVERED = 'DELIVERED', 'Delivered'
        COMPLETED = 'COMPLETED', 'Completed'
        CANCELLED = 'CANCELLED', 'Cancelled'
        PARTIALLY_CANCELLED = 'PARTIALLY_CANCELLED', 'Partially Cancelled'
        RETURN_REQUESTED = 'RETURN_REQUESTED', 'Return Requested'
        PARTIALLY_RETURNED = 'PARTIALLY_RETURNED', 'Partially Returned'
        RETURNED = 'RETURNED', 'Returned'

    customer_order = models.ForeignKey(CustomerOrder, on_delete=models.PROTECT, related_name='vendororders')
    vendor = models.ForeignKey('vendors.Vendor', on_delete=models.PROTECT, related_name='vendor_orders')
    vendor_order_number = models.CharField(max_length=50, blank=True)
    status = models.CharField(max_length=30, choices=Status.choices, default=Status.PENDING)

    items_subtotal = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    discount_total = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    tax_total = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    shipping_total = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    vendor_total = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    commission_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    gateway_fee_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    net_payable = models.DecimalField(max_digits=12, decimal_places=2, default=0)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'orders_vendor_order'
        constraints = [
            models.UniqueConstraint(fields=['customer_order', 'vendor'], name='uq_customer_vendor_order'),
        ]
        indexes = [
            models.Index(fields=['vendor', 'status']),
            models.Index(fields=['customer_order']),
        ]

    def __str__(self):
        return f"{self.vendor_order_number or self.pk} ({self.vendor.name})"


class OrderItem(models.Model):
    """Line item with historical price snapshots."""

    class Status(models.TextChoices):
        PENDING = 'PENDING', 'Pending'
        CONFIRMED = 'CONFIRMED', 'Confirmed'
        SHIPPED = 'SHIPPED', 'Shipped'
        DELIVERED = 'DELIVERED', 'Delivered'
        CANCELLED = 'CANCELLED', 'Cancelled'
        RETURN_REQUESTED = 'RETURN_REQUESTED', 'Return Requested'
        RETURNED = 'RETURNED', 'Returned'

    vendor_order = models.ForeignKey(VendorOrder, on_delete=models.PROTECT, related_name='items')
    sku = models.ForeignKey('vendors.SKU', on_delete=models.PROTECT, related_name='order_items')

    # Historical snapshots (do not change even if product/SKU changes later)
    product_name_snapshot = models.CharField(max_length=255)
    variant_label_snapshot = models.CharField(max_length=255, blank=True)
    sku_code_snapshot = models.CharField(max_length=100)
    unit_price = models.DecimalField(max_digits=12, decimal_places=2)
    mrp = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    discount_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    tax_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    tax_percent = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    shipping_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    quantity = models.IntegerField()
    line_total = models.DecimalField(max_digits=12, decimal_places=2)
    status = models.CharField(max_length=30, choices=Status.choices, default=Status.PENDING)

    class Meta:
        db_table = 'orders_order_item'
        constraints = [
            models.UniqueConstraint(fields=['vendor_order', 'sku'], name='uq_vendor_order_sku'),
            models.CheckConstraint(condition=models.Q(quantity__gt=0), name='ck_order_item_qty_positive'),
            models.CheckConstraint(condition=models.Q(unit_price__gte=0), name='ck_order_item_price_nonneg'),
            models.CheckConstraint(condition=models.Q(line_total__gte=0), name='ck_order_item_line_total_nonneg'),
        ]
        indexes = [
            models.Index(fields=['vendor_order']),
        ]

    def __str__(self):
        return f"{self.quantity} x {self.product_name_snapshot} ({self.sku_code_snapshot})"


class OrderStatusHistory(models.Model):
    order = models.ForeignKey(CustomerOrder, on_delete=models.CASCADE, related_name='status_history')
    vendor_order = models.ForeignKey(VendorOrder, on_delete=models.CASCADE, null=True, blank=True, related_name='status_history')
    previous_status = models.CharField(max_length=30)
    new_status = models.CharField(max_length=30)
    changed_by = models.ForeignKey('accounts.User', on_delete=models.SET_NULL, null=True, blank=True)
    reason = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'orders_order_status_history'
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.previous_status} → {self.new_status}"


class CancellationRequest(models.Model):
    class Status(models.TextChoices):
        PENDING = 'PENDING', 'Pending'
        APPROVED = 'APPROVED', 'Approved'
        REJECTED = 'REJECTED', 'Rejected'

    order = models.ForeignKey(CustomerOrder, on_delete=models.CASCADE, related_name='cancellation_requests')
    requested_by = models.ForeignKey('accounts.User', on_delete=models.SET_NULL, null=True)
    reason = models.TextField()
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'orders_cancellation_request'

    def __str__(self):
        return f"Cancellation for {self.order.order_number} ({self.status})"


class CancellationItem(models.Model):
    cancellation_request = models.ForeignKey(CancellationRequest, on_delete=models.CASCADE, related_name='items')
    order_item = models.ForeignKey(OrderItem, on_delete=models.CASCADE, related_name='cancellation_items')
    quantity = models.IntegerField()
    refund_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)

    class Meta:
        db_table = 'orders_cancellation_item'

    def __str__(self):
        return f"Cancel {self.quantity} of {self.order_item.sku_code_snapshot}"