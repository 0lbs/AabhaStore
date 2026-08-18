from django.db import models


class Warehouse(models.Model):
    """Physical storage location (vendor-owned or platform)."""
    vendor = models.ForeignKey(
        'vendors.Vendor', on_delete=models.CASCADE,
        null=True, blank=True, related_name='warehouses'
    )  # Null = platform warehouse
    name = models.CharField(max_length=150)
    address_line1 = models.CharField(max_length=255)
    address_line2 = models.CharField(max_length=255, blank=True)
    city = models.CharField(max_length=100)
    state = models.CharField(max_length=100, blank=True)
    postal_code = models.CharField(max_length=20)
    country = models.CharField(max_length=100, default='India')
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'inventory_warehouse'

    def __str__(self):
        return f"{self.name} ({self.city})"


class StockLevel(models.Model):
    """Current stock quantities per SKU per warehouse."""
    sku = models.ForeignKey('vendors.SKU', on_delete=models.CASCADE, related_name='stock_levels')
    warehouse = models.ForeignKey(Warehouse, on_delete=models.CASCADE, related_name='stock_levels')
    available_qty = models.IntegerField(default=0)
    reserved_qty = models.IntegerField(default=0)
    damaged_qty = models.IntegerField(default=0)
    version = models.IntegerField(default=0)  # Optimistic locking
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'inventory_stock_level'
        constraints = [
            models.UniqueConstraint(fields=['sku', 'warehouse'], name='uq_stock_sku_warehouse'),
            models.CheckConstraint(
                condition=models.Q(available_qty__gte=0),
                name='ck_stock_available_nonneg',
            ),
            models.CheckConstraint(
                condition=models.Q(reserved_qty__gte=0),
                name='ck_stock_reserved_nonneg',
            ),
            models.CheckConstraint(
                condition=models.Q(damaged_qty__gte=0),
                name='ck_stock_damaged_nonneg',
            ),
        ]

    def __str__(self):
        return f"{self.sku.sku_code} @ {self.warehouse.name}: {self.available_qty} avail"

    @property
    def total_qty(self):
        return self.available_qty + self.reserved_qty + self.damaged_qty


class InventoryTransaction(models.Model):
    """Append-only inventory ledger."""

    class TransactionType(models.TextChoices):
        STOCK_IN = 'STOCK_IN', 'Stock In'
        SALE = 'SALE', 'Sale'
        RESERVATION = 'RESERVATION', 'Reservation'
        RESERVATION_RELEASE = 'RESERVATION_RELEASE', 'Reservation Release'
        RETURN = 'RETURN', 'Return'
        DAMAGE = 'DAMAGE', 'Damage'
        ADJUSTMENT = 'ADJUSTMENT', 'Adjustment'
        TRANSFER = 'TRANSFER', 'Transfer'

    sku = models.ForeignKey('vendors.SKU', on_delete=models.PROTECT, related_name='inventory_transactions')
    warehouse = models.ForeignKey(Warehouse, on_delete=models.PROTECT, related_name='inventory_transactions')
    transaction_type = models.CharField(max_length=30, choices=TransactionType.choices)
    quantity = models.IntegerField()  # Signed: negative for outflow
    reference_type = models.CharField(max_length=50, blank=True)  # ORDER, RETURN, etc.
    reference_id = models.CharField(max_length=50, blank=True)
    balance_after = models.IntegerField()  # Available qty after this transaction
    notes = models.TextField(blank=True)
    created_by = models.ForeignKey(
        'accounts.User', on_delete=models.SET_NULL, null=True, blank=True
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'inventory_inventory_transaction'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['sku', 'created_at']),
            models.Index(fields=['reference_type', 'reference_id']),
        ]

    def __str__(self):
        return f"{self.transaction_type} {self.quantity} of {self.sku.sku_code}"


class StockReservation(models.Model):
    """Active stock reservation tied to checkout/order."""

    class Status(models.TextChoices):
        ACTIVE = 'ACTIVE', 'Active'
        CONVERTED = 'CONVERTED', 'Converted to Sale'
        RELEASED = 'RELEASED', 'Released'
        EXPIRED = 'EXPIRED', 'Expired'

    sku = models.ForeignKey('vendors.SKU', on_delete=models.CASCADE, related_name='reservations')
    warehouse = models.ForeignKey(Warehouse, on_delete=models.CASCADE, related_name='reservations')
    order = models.ForeignKey(
        'orders.CustomerOrder', on_delete=models.CASCADE,
        null=True, blank=True, related_name='reservations'
    )
    quantity = models.IntegerField()
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.ACTIVE)
    expires_at = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'inventory_stock_reservation'
        indexes = [
            models.Index(fields=['status', 'expires_at']),
            models.Index(fields=['sku']),
        ]

    def __str__(self):
        return f"Reservation of {self.quantity} {self.sku.sku_code} ({self.status})"