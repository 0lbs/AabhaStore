from django.db import models


class CustomerInvoice(models.Model):
    """Customer-facing invoice for a CustomerOrder. Snapshot-based."""
    invoice_number = models.CharField(max_length=30, unique=True)
    order = models.ForeignKey('orders.CustomerOrder', on_delete=models.PROTECT, related_name='invoices')

    billing_address_snapshot = models.JSONField(default=dict)
    shipping_address_snapshot = models.JSONField(default=dict)

    items_subtotal = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    discount_total = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    tax_total = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    shipping_total = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    grand_total = models.DecimalField(max_digits=12, decimal_places=2, default=0)

    payment_reference = models.CharField(max_length=200, blank=True)
    pdf = models.FileField(upload_to='invoices/customer/', null=True, blank=True)
    pdf_key = models.CharField(max_length=500, blank=True)  # S3 key
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'invoices_customer_invoice'

    def __str__(self):
        return self.invoice_number


class CustomerInvoiceItem(models.Model):
    invoice = models.ForeignKey(CustomerInvoice, on_delete=models.CASCADE, related_name='items')
    product_name_snapshot = models.CharField(max_length=255)
    sku_code_snapshot = models.CharField(max_length=100)
    unit_price = models.DecimalField(max_digits=12, decimal_places=2)
    quantity = models.IntegerField()
    tax_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    line_total = models.DecimalField(max_digits=12, decimal_places=2)

    class Meta:
        db_table = 'invoices_customer_invoice_item'

    def __str__(self):
        return f"{self.quantity} x {self.product_name_snapshot}"


class VendorInvoice(models.Model):
    """Vendor-facing invoice with customizable numbering/branding."""
    invoice_number = models.CharField(max_length=30, unique=True)
    vendor_order = models.ForeignKey('orders.VendorOrder', on_delete=models.PROTECT, related_name='invoices')
    vendor = models.ForeignKey('vendors.Vendor', on_delete=models.PROTECT, related_name='invoices')

    items_subtotal = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    discount_total = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    tax_total = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    shipping_total = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    commission_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    gateway_fee_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    net_payable = models.DecimalField(max_digits=12, decimal_places=2, default=0)

    payment_reference = models.CharField(max_length=200, blank=True)
    pdf = models.FileField(upload_to='invoices/vendor/', null=True, blank=True)
    pdf_key = models.CharField(max_length=500, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'invoices_vendor_invoice'

    def __str__(self):
        return self.invoice_number


class VendorInvoiceItem(models.Model):
    invoice = models.ForeignKey(VendorInvoice, on_delete=models.CASCADE, related_name='items')
    product_name_snapshot = models.CharField(max_length=255)
    sku_code_snapshot = models.CharField(max_length=100)
    unit_price = models.DecimalField(max_digits=12, decimal_places=2)
    quantity = models.IntegerField()
    tax_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    line_total = models.DecimalField(max_digits=12, decimal_places=2)

    class Meta:
        db_table = 'invoices_vendor_invoice_item'

    def __str__(self):
        return f"{self.quantity} x {self.product_name_snapshot}"