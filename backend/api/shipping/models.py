from django.db import models


class Courier(models.Model):
    name = models.CharField(max_length=150)
    is_active = models.BooleanField(default=True)
    webhook_secret = models.CharField(max_length=255, blank=True)  # For tracking webhooks
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'shipping_courier'

    def __str__(self):
        return self.name


class Shipment(models.Model):
    """Per-VendorOrder shipment."""

    class Status(models.TextChoices):
        CREATED = 'CREATED', 'Created'
        READY = 'READY', 'Ready'
        PICKED_UP = 'PICKED_UP', 'Picked Up'
        IN_TRANSIT = 'IN_TRANSIT', 'In Transit'
        OUT_FOR_DELIVERY = 'OUT_FOR_DELIVERY', 'Out for Delivery'
        DELIVERED = 'DELIVERED', 'Delivered'
        FAILED_DELIVERY = 'FAILED_DELIVERY', 'Failed Delivery'
        RETURNED = 'RETURNED', 'Returned'
        CANCELLED = 'CANCELLED', 'Cancelled'

    vendor_order = models.ForeignKey('orders.VendorOrder', on_delete=models.PROTECT, related_name='shipments')
    courier = models.ForeignKey(Courier, on_delete=models.PROTECT, related_name='shipments')
    tracking_number = models.CharField(max_length=100, blank=True)
    status = models.CharField(max_length=30, choices=Status.choices, default=Status.CREATED)
    shipped_at = models.DateTimeField(null=True, blank=True)
    delivered_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'shipping_shipment'
        indexes = [
            models.Index(fields=['status']),
            models.Index(fields=['tracking_number']),
        ]

    def __str__(self):
        return f"Shipment {self.tracking_number} ({self.status})"


class ShipmentItem(models.Model):
    shipment = models.ForeignKey(Shipment, on_delete=models.CASCADE, related_name='items')
    order_item = models.ForeignKey('orders.OrderItem', on_delete=models.PROTECT, related_name='shipment_items')
    quantity = models.IntegerField()

    class Meta:
        db_table = 'shipping_shipment_item'

    def __str__(self):
        return f"{self.quantity} of {self.order_item.sku_code_snapshot}"


class ShippingRate(models.Model):
    """Weight-based shipping rate slabs per vendor."""
    vendor = models.ForeignKey('vendors.Vendor', on_delete=models.CASCADE, related_name='shipping_rates')
    min_weight_grams = models.IntegerField(default=0)
    max_weight_grams = models.IntegerField(null=True, blank=True)
    rate = models.DecimalField(max_digits=10, decimal_places=2)
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = 'shipping_shipping_rate'
        ordering = ['min_weight_grams']

    def __str__(self):
        return f"{self.vendor.name}: {self.min_weight_grams}-{self.max_weight_grams}g = ₹{self.rate}"


class TrackingEvent(models.Model):
    class Status(models.TextChoices):
        PICKED_UP = 'PICKED_UP', 'Picked Up'
        IN_TRANSIT = 'IN_TRANSIT', 'In Transit'
        OUT_FOR_DELIVERY = 'OUT_FOR_DELIVERY', 'Out for Delivery'
        DELIVERED = 'DELIVERED', 'Delivered'
        FAILED_DELIVERY = 'FAILED_DELIVERY', 'Failed Delivery'
        RETURNED = 'RETURNED', 'Returned'

    shipment = models.ForeignKey(Shipment, on_delete=models.CASCADE, related_name='tracking_events')
    status = models.CharField(max_length=30, choices=Status.choices)
    location = models.CharField(max_length=200, blank=True)
    description = models.TextField(blank=True)
    event_time = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'shipping_tracking_event'
        ordering = ['event_time']
        indexes = [
            models.Index(fields=['shipment']),
        ]

    def __str__(self):
        return f"{self.shipment.tracking_number}: {self.status} @ {self.event_time}"