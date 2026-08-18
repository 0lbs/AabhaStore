from django.db import models


class Currency(models.Model):
    """Supported display currencies with exchange rates."""
    code = models.CharField(max_length=3, unique=True)
    symbol = models.CharField(max_length=5)
    name = models.CharField(max_length=100)
    is_base = models.BooleanField(default=False)
    exchange_rate = models.DecimalField(max_digits=15, decimal_places=6, default=1.0)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'finance_currency'
        ordering = ['code']

    def __str__(self):
        return f"{self.code} ({self.symbol})"


class JournalEntry(models.Model):
    """Double-entry ledger header. Append-only."""
    entry_number = models.CharField(max_length=30, unique=True)
    entry_date = models.DateField()
    reference_type = models.CharField(max_length=50, blank=True)
    reference_id = models.CharField(max_length=50, blank=True)
    memo = models.TextField(blank=True)
    created_by = models.ForeignKey(
        'accounts.User', on_delete=models.SET_NULL, null=True, blank=True
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'finance_journal_entry'
        ordering = ['-entry_date', '-created_at']

    def __str__(self):
        return self.entry_number

    @property
    def is_balanced(self):
        total_debit = sum(line.debit for line in self.lines.all())
        total_credit = sum(line.credit for line in self.lines.all())
        return total_debit == total_credit


class JournalEntryLine(models.Model):
    """Debit/credit line of a journal entry."""

    class Account(models.TextChoices):
        CASH = 'CASH', 'Cash'
        CUSTOMER_PAYABLE = 'CUSTOMER_PAYABLE', 'Customer Payable'
        VENDOR_PAYABLE = 'VENDOR_PAYABLE', 'Vendor Payable'
        COMMISSION_REVENUE = 'COMMISSION_REVENUE', 'Commission Revenue'
        GATEWAY_FEE = 'GATEWAY_FEE', 'Gateway Fee'
        SHIPPING_REVENUE = 'SHIPPING_REVENUE', 'Shipping Revenue'
        SHIPPING_COST = 'SHIPPING_COST', 'Shipping Cost'
        TAX_PAYABLE = 'TAX_PAYABLE', 'Tax Payable'
        REFUND_PAYABLE = 'REFUND_PAYABLE', 'Refund Payable'
        ADJUSTMENT = 'ADJUSTMENT', 'Adjustment'

    journal_entry = models.ForeignKey(JournalEntry, on_delete=models.CASCADE, related_name='lines')
    account = models.CharField(max_length=30, choices=Account.choices)
    debit = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    credit = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    memo = models.CharField(max_length=255, blank=True)

    class Meta:
        db_table = 'finance_journal_entry_line'
        constraints = [
            models.CheckConstraint(condition=models.Q(debit__gte=0), name='ck_journal_debit_nonneg'),
            models.CheckConstraint(condition=models.Q(credit__gte=0), name='ck_journal_credit_nonneg'),
            # Either debit or credit, but not both
            models.CheckConstraint(
                condition=models.Q(debit__gt=0, credit=0) | models.Q(debit=0, credit__gt=0),
                name='ck_journal_single_side'
            ),
        ]

    def __str__(self):
        return f"{self.account}: D₹{self.debit} C₹{self.credit}"


class Settlement(models.Model):
    """Periodic vendor settlement with stored snapshots."""

    class Status(models.TextChoices):
        PENDING = 'PENDING', 'Pending'
        CALCULATED = 'CALCULATED', 'Calculated'
        APPROVED = 'APPROVED', 'Approved'
        PAID = 'PAID', 'Paid'
        FAILED = 'FAILED', 'Failed'

    settlement_number = models.CharField(max_length=30, unique=True)
    vendor = models.ForeignKey('vendors.Vendor', on_delete=models.PROTECT, related_name='settlements')
    period_start = models.DateField()
    period_end = models.DateField()
    gross_sales = models.DecimalField(max_digits=15, decimal_places=2, default=0)
    commission = models.DecimalField(max_digits=15, decimal_places=2, default=0)
    gateway_fees = models.DecimalField(max_digits=15, decimal_places=2, default=0)
    shipping_fees = models.DecimalField(max_digits=15, decimal_places=2, default=0)
    refunds = models.DecimalField(max_digits=15, decimal_places=2, default=0)
    adjustments = models.DecimalField(max_digits=15, decimal_places=2, default=0)
    net_payable = models.DecimalField(max_digits=15, decimal_places=2, default=0)
    currency = models.CharField(max_length=3, default='INR')
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'finance_settlement'
        constraints = [
            models.UniqueConstraint(
                fields=['vendor', 'period_start', 'period_end'],
                name='uq_settlement_period'
            ),
            models.CheckConstraint(condition=models.Q(net_payable__gte=0), name='ck_settlement_net_nonneg'),
        ]
        indexes = [
            models.Index(fields=['vendor', 'period_start']),
        ]

    def __str__(self):
        return self.settlement_number


class SettlementItem(models.Model):
    """Order-level breakdown within a settlement."""
    settlement = models.ForeignKey(Settlement, on_delete=models.CASCADE, related_name='items')
    vendor_order = models.ForeignKey('orders.VendorOrder', on_delete=models.PROTECT, related_name='settlement_items')
    order_total = models.DecimalField(max_digits=12, decimal_places=2)
    commission = models.DecimalField(max_digits=12, decimal_places=2)
    gateway_fee = models.DecimalField(max_digits=12, decimal_places=2)
    net_amount = models.DecimalField(max_digits=12, decimal_places=2)

    class Meta:
        db_table = 'finance_settlement_item'

    def __str__(self):
        return f"{self.vendor_order} - net ₹{self.net_amount}"


class Payout(models.Model):
    """Actual money transfer to vendor bank."""

    class Status(models.TextChoices):
        PENDING = 'PENDING', 'Pending'
        PROCESSING = 'PROCESSING', 'Processing'
        COMPLETED = 'COMPLETED', 'Completed'
        FAILED = 'FAILED', 'Failed'

    payout_number = models.CharField(max_length=30, unique=True)
    vendor = models.ForeignKey('vendors.Vendor', on_delete=models.PROTECT, related_name='payouts')
    bank_account = models.ForeignKey('vendors.VendorBankAccount', on_delete=models.PROTECT, null=True, blank=True, related_name='payouts')
    amount = models.DecimalField(max_digits=15, decimal_places=2)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    gateway_payout_id = models.CharField(max_length=200, blank=True)
    error_message = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'finance_payout'
        indexes = [
            models.Index(fields=['status']),
        ]

    def __str__(self):
        return self.payout_number


class PayoutItem(models.Model):
    payout = models.ForeignKey(Payout, on_delete=models.CASCADE, related_name='items')
    settlement = models.ForeignKey(Settlement, on_delete=models.PROTECT, related_name='payouts')
    amount = models.DecimalField(max_digits=15, decimal_places=2)

    class Meta:
        db_table = 'finance_payout_item'

    def __str__(self):
        return f"{self.settlement.settlement_number} → {self.amount}"