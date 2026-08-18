import uuid

from django.db import models


class PaymentGateway(models.Model):
    """Configured payment gateway."""

    class Name(models.TextChoices):
        RAZORPAY = 'RAZORPAY', 'Razorpay'
        CASHFREE = 'CASHFREE', 'Cashfree'
        PAYU = 'PAYU', 'PayU'
        COD = 'COD', 'Cash on Delivery'
        MANUAL = 'MANUAL', 'Manual'

    name = models.CharField(max_length=20, choices=Name.choices, unique=True)
    is_active = models.BooleanField(default=True)
    config = models.JSONField(default=dict)  # API keys, webhook secrets (env-referenced)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'payments_payment_gateway'

    def __str__(self):
        return self.name


class Payment(models.Model):

    class Status(models.TextChoices):
        INITIATED = 'INITIATED', 'Initiated'
        PENDING = 'PENDING', 'Pending'
        AUTHORIZED = 'AUTHORIZED', 'Authorized'
        CAPTURED = 'CAPTURED', 'Captured'
        COMPLETED = 'COMPLETED', 'Completed'
        FAILED = 'FAILED', 'Failed'
        TIMEOUT = 'TIMEOUT', 'Timeout'
        REFUNDED = 'REFUNDED', 'Refunded'
        PARTIALLY_REFUNDED = 'PARTIALLY_REFUNDED', 'Partially Refunded'

    order = models.ForeignKey('orders.CustomerOrder', on_delete=models.PROTECT, related_name='payments')
    gateway = models.CharField(max_length=30, choices=PaymentGateway.Name.choices, default=PaymentGateway.Name.RAZORPAY)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    status = models.CharField(max_length=30, choices=Status.choices, default=Status.INITIATED)
    gateway_payment_id = models.CharField(max_length=200, blank=True)
    idempotency_key = models.CharField(max_length=128, unique=True, default=uuid.uuid4)
    payment_proof = models.FileField(upload_to='payment_proofs/', null=True, blank=True)
    verified_by = models.ForeignKey(
        'accounts.User', on_delete=models.SET_NULL, null=True, blank=True,
        related_name='verified_payments'
    )
    verified_at = models.DateTimeField(null=True, blank=True)
    error_message = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'payments_payment'
        indexes = [
            models.Index(fields=['order']),
            models.Index(fields=['gateway_payment_id']),
            models.Index(fields=['status']),
        ]

    def __str__(self):
        return f"Payment {self.idempotency_key[:8]} - {self.status}"

    @property
    def captured_amount(self):
        return self.amount

    @property
    def refunded_amount(self):
        return sum(r.amount for r in self.refunds.filter(status='COMPLETED'))


class PaymentTransaction(models.Model):
    class TransactionType(models.TextChoices):
        AUTHORIZE = 'AUTHORIZE', 'Authorize'
        CAPTURE = 'CAPTURE', 'Capture'
        REFUND = 'REFUND', 'Refund'

    class Status(models.TextChoices):
        SUCCESS = 'SUCCESS', 'Success'
        FAILED = 'FAILED', 'Failed'
        PENDING = 'PENDING', 'Pending'

    payment = models.ForeignKey(Payment, on_delete=models.CASCADE, related_name='transactions')
    transaction_type = models.CharField(max_length=20, choices=TransactionType.choices)
    gateway_transaction_id = models.CharField(max_length=200, blank=True)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    raw_request = models.JSONField(default=dict, blank=True)
    raw_response = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'payments_payment_transaction'

    def __str__(self):
        return f"{self.transaction_type} {self.amount} - {self.status}"


class PaymentGatewayLog(models.Model):
    payment = models.ForeignKey(Payment, on_delete=models.CASCADE, related_name='gateway_logs', null=True, blank=True)
    gateway = models.CharField(max_length=30)
    endpoint = models.CharField(max_length=255, blank=True)
    request_payload = models.JSONField(default=dict, blank=True)
    response_payload = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'payments_payment_gateway_log'

    def __str__(self):
        return f"{self.gateway} log {self.created_at}"


class Refund(models.Model):
    class Status(models.TextChoices):
        INITIATED = 'INITIATED', 'Initiated'
        PROCESSING = 'PROCESSING', 'Processing'
        COMPLETED = 'COMPLETED', 'Completed'
        FAILED = 'FAILED', 'Failed'

    payment = models.ForeignKey(Payment, on_delete=models.PROTECT, related_name='refunds')
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    reason = models.TextField()
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.INITIATED)
    gateway_refund_id = models.CharField(max_length=200, blank=True)
    refund_number = models.CharField(max_length=30, unique=True, blank=True)
    initiated_by = models.ForeignKey(
        'accounts.User', on_delete=models.SET_NULL, null=True, blank=True,
        related_name='initiated_refunds'
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'payments_refund'
        indexes = [
            models.Index(fields=['payment']),
            models.Index(fields=['status']),
        ]

    def __str__(self):
        return f"Refund {self.refund_number} - {self.status}"


class RefundItem(models.Model):
    refund = models.ForeignKey(Refund, on_delete=models.CASCADE, related_name='items')
    order_item = models.ForeignKey('orders.OrderItem', on_delete=models.PROTECT, related_name='refund_items')
    quantity = models.IntegerField()
    amount = models.DecimalField(max_digits=12, decimal_places=2)

    class Meta:
        db_table = 'payments_refund_item'

    def __str__(self):
        return f"Refund {self.amount} for {self.order_item.sku_code_snapshot}"