from django.db import models


class DailySalesAggregate(models.Model):
    """Platform-level daily sales aggregation."""
    date = models.DateField(unique=True)
    gmv = models.DecimalField(max_digits=15, decimal_places=2, default=0)
    order_count = models.IntegerField(default=0)
    customer_count = models.IntegerField(default=0)
    revenue = models.DecimalField(max_digits=15, decimal_places=2, default=0)
    commission = models.DecimalField(max_digits=15, decimal_places=2, default=0)
    refunds = models.DecimalField(max_digits=15, decimal_places=2, default=0)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'reporting_daily_sales_aggregate'

    def __str__(self):
        return f"{self.date}: GMV ₹{self.gmv}"


class VendorDailySalesAggregate(models.Model):
    """Per-vendor daily sales aggregation."""
    vendor = models.ForeignKey('vendors.Vendor', on_delete=models.CASCADE, related_name='daily_aggregates')
    date = models.DateField()
    gmv = models.DecimalField(max_digits=15, decimal_places=2, default=0)
    order_count = models.IntegerField(default=0)
    commission = models.DecimalField(max_digits=15, decimal_places=2, default=0)
    net_payable = models.DecimalField(max_digits=15, decimal_places=2, default=0)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'reporting_vendor_daily_sales_aggregate'
        constraints = [
            models.UniqueConstraint(fields=['vendor', 'date'], name='uq_vendor_daily_aggregate'),
        ]

    def __str__(self):
        return f"{self.vendor.name}: {self.date} GMV ₹{self.gmv}"