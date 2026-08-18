from django.db import models


class ReturnReason(models.Model):
    name = models.CharField(max_length=150)
    is_active = models.BooleanField(default=True)
    sort_order = models.IntegerField(default=0)

    class Meta:
        db_table = 'returns_return_reason'

    def __str__(self):
        return self.name


class ReturnRequest(models.Model):
    """Customer return request for a VendorOrder."""

    class Status(models.TextChoices):
        REQUESTED = 'REQUESTED', 'Requested'
        UNDER_REVIEW = 'UNDER_REVIEW', 'Under Review'
        APPROVED = 'APPROVED', 'Approved'
        PICKUP_SCHEDULED = 'PICKUP_SCHEDULED', 'Pickup Scheduled'
        RECEIVED = 'RECEIVED', 'Received'
        INSPECTED = 'INSPECTED', 'Inspected'
        REFUND_INITIATED = 'REFUND_INITIATED', 'Refund Initiated'
        REFUNDED = 'REFUNDED', 'Refunded'
        REJECTED = 'REJECTED', 'Rejected'
        CANCELLED = 'CANCELLED', 'Cancelled'

    return_number = models.CharField(max_length=30, unique=True, blank=True)
    order = models.ForeignKey('orders.CustomerOrder', on_delete=models.PROTECT, related_name='return_requests')
    vendor_order = models.ForeignKey('orders.VendorOrder', on_delete=models.PROTECT, related_name='return_requests')
    customer = models.ForeignKey('accounts.User', on_delete=models.PROTECT, related_name='return_requests')
    reason = models.ForeignKey(ReturnReason, on_delete=models.PROTECT, related_name='return_requests')
    status = models.CharField(max_length=30, choices=Status.choices, default=Status.REQUESTED)
    customer_notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'returns_return_request'
        indexes = [
            models.Index(fields=['status']),
            models.Index(fields=['customer']),
        ]

    def __str__(self):
        return self.return_number or f"Return #{self.pk}"

    @property
    def total_amount(self):
        return sum(item.refund_amount for item in self.items.all())


class ReturnItem(models.Model):
    return_request = models.ForeignKey(ReturnRequest, on_delete=models.CASCADE, related_name='items')
    order_item = models.ForeignKey('orders.OrderItem', on_delete=models.PROTECT, related_name='return_items')
    quantity = models.IntegerField()
    condition_notes = models.TextField(blank=True)
    refund_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)

    class Meta:
        db_table = 'returns_return_item'
        indexes = [
            models.Index(fields=['order_item']),
        ]

    def __str__(self):
        return f"{self.quantity} of {self.order_item.sku_code_snapshot}"


class ReturnStatusHistory(models.Model):
    return_request = models.ForeignKey(ReturnRequest, on_delete=models.CASCADE, related_name='status_history')
    previous_status = models.CharField(max_length=30, blank=True)
    new_status = models.CharField(max_length=30)
    changed_by = models.ForeignKey('accounts.User', on_delete=models.SET_NULL, null=True, blank=True)
    reason = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'returns_return_status_history'
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.previous_status} → {self.new_status}"


class ReturnInspection(models.Model):
    class Result(models.TextChoices):
        APPROVED = 'APPROVED', 'Approved'
        REJECTED = 'REJECTED', 'Rejected'
        PARTIAL = 'PARTIAL', 'Partial'

    return_request = models.ForeignKey(ReturnRequest, on_delete=models.CASCADE, related_name='inspections')
    inspected_by = models.ForeignKey('accounts.User', on_delete=models.SET_NULL, null=True)
    result = models.CharField(max_length=20, choices=Result.choices)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'returns_return_inspection'

    def __str__(self):
        return f"{self.return_request.return_number} - {self.result}"