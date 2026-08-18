from datetime import date

from django.db import models


class Vendor(models.Model):
    """Vendor/seller profile."""

    class Status(models.TextChoices):
        PENDING = 'PENDING', 'Pending'
        ACTIVE = 'ACTIVE', 'Active'
        SUSPENDED = 'SUSPENDED', 'Suspended'
        CLOSED = 'CLOSED', 'Closed'

    class ShippingStrategy(models.TextChoices):
        FLAT_ORDER = 'FLAT_ORDER', 'Flat Rate per Order'
        FLAT_VENDOR = 'FLAT_VENDOR', 'Flat Rate per Vendor'
        PER_ITEM = 'PER_ITEM', 'Per Item'
        WEIGHT = 'WEIGHT', 'Weight Based'
        FREE = 'FREE', 'Free Shipping'

    class ReturnShippingBearer(models.TextChoices):
        CUSTOMER = 'CUSTOMER', 'Customer'
        VENDOR = 'VENDOR', 'Vendor'
        PLATFORM = 'PLATFORM', 'Platform'

    class RefundPolicy(models.TextChoices):
        AFTER_INSPECTION = 'AFTER_INSPECTION', 'After Inspection'
        ON_APPROVAL = 'ON_APPROVAL', 'On Approval'

    class SettlementPeriod(models.TextChoices):
        WEEKLY = 'WEEKLY', 'Weekly'
        BIWEEKLY = 'BIWEEKLY', 'Bi-Weekly'
        MONTHLY = 'MONTHLY', 'Monthly'

    class TaxRemittance(models.TextChoices):
        PLATFORM = 'PLATFORM', 'Platform'
        VENDOR = 'VENDOR', 'Vendor'

    name = models.CharField(max_length=200)
    slug = models.SlugField(unique=True, blank=True)
    description = models.TextField(blank=True)
    logo = models.ImageField(upload_to='vendors/logos/', null=True, blank=True)
    logo_key = models.CharField(max_length=500, blank=True)

    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.PENDING
    )

    # Business configuration
    commission_percent = models.DecimalField(max_digits=5, decimal_places=2, default=5.00)
    shipping_strategy = models.CharField(
        max_length=20, choices=ShippingStrategy.choices, default=ShippingStrategy.FLAT_VENDOR
    )
    free_shipping_threshold = models.DecimalField(
        max_digits=12, decimal_places=2, null=True, blank=True
    )
    return_shipping_bearer = models.CharField(
        max_length=20, choices=ReturnShippingBearer.choices, default=ReturnShippingBearer.VENDOR
    )
    refund_policy = models.CharField(
        max_length=20, choices=RefundPolicy.choices, default=RefundPolicy.AFTER_INSPECTION
    )
    settlement_period = models.CharField(
        max_length=20, choices=SettlementPeriod.choices, default=SettlementPeriod.BIWEEKLY
    )
    min_payout_threshold = models.DecimalField(max_digits=12, decimal_places=2, default=100.00)
    cancellation_window_hours = models.IntegerField(null=True, blank=True)
    return_window_days = models.IntegerField(null=True, blank=True)
    tax_remittance = models.CharField(
        max_length=20, choices=TaxRemittance.choices, default=TaxRemittance.PLATFORM
    )

    # Invoice customization
    invoice_logo = models.ImageField(upload_to='vendors/invoices/', null=True, blank=True)
    invoice_prefix = models.CharField(max_length=20, blank=True)
    invoice_suffix = models.CharField(max_length=20, blank=True)
    invoice_footer_text = models.TextField(blank=True)
    invoice_theme = models.JSONField(default=dict, blank=True)

    # Order number customization
    order_prefix = models.CharField(max_length=20, blank=True)
    order_suffix = models.CharField(max_length=20, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'vendors_vendor'
        indexes = [
            models.Index(fields=['status']),
        ]

    def __str__(self):
        return self.name

    @property
    def is_verified(self):
        return self.status == self.Status.ACTIVE

    def effective_cancellation_window(self) -> int:
        return self.cancellation_window_hours or 24

    def effective_return_window(self) -> int:
        return self.return_window_days or 7


class VendorUser(models.Model):
    """Vendor ↔ User membership with role."""

    class Role(models.TextChoices):
        OWNER = 'OWNER', 'Owner'
        MANAGER = 'MANAGER', 'Manager'
        INVENTORY = 'INVENTORY', 'Inventory Manager'
        FINANCE = 'FINANCE', 'Finance User'
        SUPPORT = 'SUPPORT', 'Support User'

    vendor = models.ForeignKey(Vendor, on_delete=models.CASCADE, related_name='users')
    user = models.ForeignKey('accounts.User', on_delete=models.CASCADE, related_name='vendor_memberships')
    role = models.CharField(max_length=20, choices=Role.choices, default=Role.MANAGER)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'vendors_vendor_user'
        constraints = [
            models.UniqueConstraint(fields=['vendor', 'user'], name='uq_vendor_user'),
        ]

    def __str__(self):
        return f"{self.user.email} @ {self.vendor.name} ({self.role})"

    def can_manage_profile(self):
        return self.role in (self.Role.OWNER, self.Role.MANAGER)

    def can_manage_users(self):
        return self.role == self.Role.OWNER

    def can_manage_products(self):
        return self.role in (self.Role.OWNER, self.Role.MANAGER, self.Role.INVENTORY)

    def can_manage_inventory(self):
        return self.role in (self.Role.OWNER, self.Role.MANAGER, self.Role.INVENTORY)

    def can_process_orders(self):
        return self.role in (self.Role.OWNER, self.Role.MANAGER, self.Role.SUPPORT)

    def can_view_finance(self):
        return self.role in (self.Role.OWNER, self.Role.MANAGER, self.Role.FINANCE)


class VendorAddress(models.Model):
    vendor = models.ForeignKey(Vendor, on_delete=models.CASCADE, related_name='addresses')
    label = models.CharField(max_length=50, blank=True, default='')
    line1 = models.CharField(max_length=255)
    line2 = models.CharField(max_length=255, blank=True)
    city = models.CharField(max_length=100)
    state = models.CharField(max_length=100)
    postal_code = models.CharField(max_length=20)
    country = models.CharField(max_length=100, default='India')
    is_registered_office = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'vendors_vendor_address'

    def __str__(self):
        return f"{self.vendor.name} - {self.line1}, {self.city}"


class VendorDocument(models.Model):
    """KYC/business document."""

    class DocumentType(models.TextChoices):
        PAN = 'PAN', 'PAN Card'
        AADHAAR = 'AADHAAR', 'Aadhaar'
        GSTIN = 'GSTIN', 'GSTIN'
        CIN = 'CIN', 'CIN / LLPIN'
        BANK_PROOF = 'BANK_PROOF', 'Bank Proof'
        ADDRESS_PROOF = 'ADDRESS_PROOF', 'Address Proof'
        OTHER = 'OTHER', 'Other'

    class Status(models.TextChoices):
        PENDING = 'PENDING', 'Pending'
        APPROVED = 'APPROVED', 'Approved'
        REJECTED = 'REJECTED', 'Rejected'

    vendor = models.ForeignKey(Vendor, on_delete=models.CASCADE, related_name='documents')
    document_type = models.CharField(max_length=30, choices=DocumentType.choices)
    document_number = models.CharField(max_length=100, blank=True)  # Masked
    file = models.FileField(upload_to='vendor_documents/', null=True, blank=True)
    file_key = models.CharField(max_length=500, blank=True)  # S3 key
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    rejection_reason = models.TextField(blank=True)
    reviewed_by = models.ForeignKey(
        'accounts.User', on_delete=models.SET_NULL, null=True, blank=True,
        related_name='reviewed_documents'
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'vendors_vendor_document'

    def __str__(self):
        return f"{self.vendor.name} - {self.document_type}"


class VendorBankAccount(models.Model):
    vendor = models.ForeignKey(Vendor, on_delete=models.CASCADE, related_name='bank_accounts')
    account_holder_name = models.CharField(max_length=200)
    bank_name = models.CharField(max_length=150)
    account_number_encrypted = models.CharField(max_length=500)  # Encrypted at rest
    ifsc_code = models.CharField(max_length=20)
    upi_id = models.CharField(max_length=100, blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'vendors_vendor_bank_account'

    def __str__(self):
        return f"{self.bank_name} - {self.account_holder_name}"

    def mask_account_number(self):
        return f"****{self.account_number_encrypted[-4:]}" if len(self.account_number_encrypted) >= 4 else '****'


class VendorCommissionRule(models.Model):
    """Commission override per vendor per category."""
    vendor = models.ForeignKey(Vendor, on_delete=models.CASCADE, related_name='commission_rules')
    category = models.ForeignKey('catalog.Category', on_delete=models.CASCADE, null=True, blank=True)
    commission_percent = models.DecimalField(max_digits=5, decimal_places=2)
    effective_from = models.DateField()
    effective_to = models.DateField(null=True, blank=True)

    class Meta:
        db_table = 'vendors_vendor_commission_rule'
        constraints = [
            models.UniqueConstraint(
                fields=['vendor', 'category'],
                name='uq_vendor_commission_category'
            ),
        ]

    def __str__(self):
        return f"{self.vendor.name} - {self.category or 'All'} - {self.commission_percent}%"


class VendorStatusHistory(models.Model):
    vendor = models.ForeignKey(Vendor, on_delete=models.CASCADE, related_name='status_history')
    previous_status = models.CharField(max_length=20)
    new_status = models.CharField(max_length=20)
    changed_by = models.ForeignKey('accounts.User', on_delete=models.SET_NULL, null=True)
    reason = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'vendors_vendor_status_history'
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.vendor.name}: {self.previous_status} → {self.new_status}"


class VendorListing(models.Model):
    """Vendor's offering of a Product."""

    class Status(models.TextChoices):
        DRAFT = 'DRAFT', 'Draft'
        ACTIVE = 'ACTIVE', 'Active'
        FLAGGED = 'FLAGGED', 'Flagged'
        REMOVED = 'REMOVED', 'Removed'

    vendor = models.ForeignKey(Vendor, on_delete=models.CASCADE, related_name='listings')
    product = models.ForeignKey('catalog.Product', on_delete=models.CASCADE, related_name='vendor_listings')
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.DRAFT)
    is_featured = models.BooleanField(default=False)

    flagged_by = models.ForeignKey(
        'accounts.User', on_delete=models.SET_NULL, null=True, blank=True,
        related_name='flagged_listings'
    )
    flagged_at = models.DateTimeField(null=True, blank=True)
    flag_reason = models.TextField(blank=True)
    unflagged_by = models.ForeignKey(
        'accounts.User', on_delete=models.SET_NULL, null=True, blank=True,
        related_name='unflagged_listings'
    )
    unflagged_at = models.DateTimeField(null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'vendors_vendor_listing'
        constraints = [
            models.UniqueConstraint(fields=['vendor', 'product'], name='uq_vendor_product_listing'),
        ]
        indexes = [
            models.Index(fields=['status']),
        ]

    def __str__(self):
        return f"{self.vendor.name} - {self.product.name}"

    @property
    def is_live(self):
        return self.status == self.Status.ACTIVE


class SKU(models.Model):
    """Purchasable unit = VendorListing + ProductVariant."""

    class Status(models.TextChoices):
        ACTIVE = 'ACTIVE', 'Active'
        INACTIVE = 'INACTIVE', 'Inactive'
        OUT_OF_STOCK = 'OUT_OF_STOCK', 'Out of Stock'

    listing = models.ForeignKey(VendorListing, on_delete=models.CASCADE, related_name='skus')
    variant = models.ForeignKey('catalog.ProductVariant', on_delete=models.CASCADE, related_name='vendor_skus')
    sku_code = models.CharField(max_length=100, unique=True)
    mrp = models.DecimalField(max_digits=12, decimal_places=2)
    selling_price = models.DecimalField(max_digits=12, decimal_places=2)
    tax_percent = models.DecimalField(max_digits=5, decimal_places=2, default=18.00)
    tax_inclusive = models.BooleanField(default=True)
    commission_percent = models.DecimalField(
        max_digits=5, decimal_places=2, null=True, blank=True
    )  # Overrides vendor/category
    is_returnable = models.BooleanField(default=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.ACTIVE)
    weight_grams = models.IntegerField(default=0)
    shipping_cost = models.DecimalField(
        max_digits=10, decimal_places=2, null=True, blank=True
    )  # Per-item shipping override
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'vendors_sku'
        constraints = [
            models.UniqueConstraint(fields=['listing', 'variant'], name='uq_listing_variant'),
        ]
        indexes = [
            models.Index(fields=['listing', 'status']),
            models.Index(fields=['selling_price']),
            models.Index(fields=['status']),
        ]

    def __str__(self):
        return f"{self.sku_code} - ₹{self.selling_price}"

    @property
    def is_active(self):
        return self.status == self.Status.ACTIVE

    @property
    def vendor(self):
        return self.listing.vendor

    @property
    def product(self):
        return self.listing.product

    @property
    def product_name_snapshot(self):
        return self.listing.product.name

    @property
    def variant_label_snapshot(self):
        return self.variant.variant_label

    def effective_commission_percent(self):
        """Resolve commission: SKU > Category rule > Vendor default."""
        if self.commission_percent is not None:
            return self.commission_percent

        category = self.listing.product.category
        rule = VendorCommissionRule.objects.filter(
            vendor=self.listing.vendor,
            category_id=category.pk,
            effective_from__lte=date.today(),
        ).filter(
            models.Q(effective_to__isnull=True) | models.Q(effective_to__gte=date.today())
        ).first()
        if rule:
            return rule.commission_percent
        return self.listing.vendor.commission_percent
