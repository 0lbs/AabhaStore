from django.db import models


class Promotion(models.Model):
    """Discount rule (coupon/scheduled)."""

    class DiscountType(models.TextChoices):
        PERCENTAGE = 'PERCENTAGE', 'Percentage'
        FIXED = 'FIXED', 'Fixed'

    class Scope(models.TextChoices):
        PRODUCT = 'PRODUCT', 'Product'
        CATEGORY = 'CATEGORY', 'Category'
        VENDOR = 'VENDOR', 'Vendor'
        ORDER = 'ORDER', 'Order'

    name = models.CharField(max_length=200)
    discount_type = models.CharField(max_length=20, choices=DiscountType.choices)
    discount_value = models.DecimalField(max_digits=8, decimal_places=2)
    scope = models.CharField(max_length=20, choices=Scope.choices, default=Scope.ORDER)
    min_order_value = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    max_discount = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField()
    usage_limit = models.IntegerField(null=True, blank=True)
    per_customer_limit = models.IntegerField(null=True, blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'promotions_promotion'
        indexes = [
            models.Index(fields=['is_active']),
            models.Index(fields=['starts_at', 'ends_at']),
        ]

    def __str__(self):
        return f"{self.name} ({self.discount_type} {self.discount_value})"


class Coupon(models.Model):
    promotion = models.ForeignKey(Promotion, on_delete=models.CASCADE, related_name='coupons')
    code = models.CharField(max_length=50, unique=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'promotions_coupon'

    def __str__(self):
        return self.code


class CouponUsage(models.Model):
    coupon = models.ForeignKey(Coupon, on_delete=models.CASCADE, related_name='usages')
    user = models.ForeignKey('accounts.User', on_delete=models.CASCADE, related_name='coupon_usages')
    order = models.ForeignKey('orders.CustomerOrder', on_delete=models.CASCADE, related_name='coupon_usages')
    used_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'promotions_coupon_usage'
        constraints = [
            models.UniqueConstraint(fields=['coupon', 'order'], name='uq_coupon_order'),
        ]

    def __str__(self):
        return f"{self.coupon.code} used by {self.user.email}"


class ScheduledDiscount(models.Model):
    """Time-based discount (festive, flash, category sales)."""

    class DiscountType(models.TextChoices):
        PERCENTAGE = 'PERCENTAGE', 'Percentage'
        FIXED = 'FIXED', 'Fixed'

    class Scope(models.TextChoices):
        SKU = 'SKU', 'SKU'
        CATEGORY = 'CATEGORY', 'Category'
        VENDOR = 'VENDOR', 'Vendor'
        ORDER = 'ORDER', 'Order'

    name = models.CharField(max_length=200)
    discount_type = models.CharField(max_length=20, choices=DiscountType.choices)
    discount_value = models.DecimalField(max_digits=8, decimal_places=2)
    scope = models.CharField(max_length=20, choices=Scope.choices)
    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField()
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'promotions_scheduled_discount'
        indexes = [
            models.Index(fields=['is_active']),
            models.Index(fields=['starts_at', 'ends_at']),
        ]

    def __str__(self):
        return f"{self.name} ({self.discount_type} {self.discount_value})"


class Campaign(models.Model):
    """Festive/flash/category/vendor marketing campaign."""

    class Type(models.TextChoices):
        FESTIVE = 'FESTIVE', 'Festive'
        FLASH = 'FLASH', 'Flash'
        CATEGORY = 'CATEGORY', 'Category'
        VENDOR = 'VENDOR', 'Vendor'

    name = models.CharField(max_length=200)
    type = models.CharField(max_length=20, choices=Type.choices)
    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField()
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'promotions_campaign'
        indexes = [
            models.Index(fields=['type', 'is_active']),
        ]

    def __str__(self):
        return self.name


class CampaignDiscount(models.Model):
    campaign = models.ForeignKey(Campaign, on_delete=models.CASCADE, related_name='discounts')

    class DiscountType(models.TextChoices):
        PERCENTAGE = 'PERCENTAGE', 'Percentage'
        FIXED = 'FIXED', 'Fixed'

    class Scope(models.TextChoices):
        SKU = 'SKU', 'SKU'
        CATEGORY = 'CATEGORY', 'Category'
        VENDOR = 'VENDOR', 'Vendor'
        ORDER = 'ORDER', 'Order'

    discount_type = models.CharField(max_length=20, choices=DiscountType.choices)
    discount_value = models.DecimalField(max_digits=8, decimal_places=2)
    scope = models.CharField(max_length=20, choices=Scope.choices)
    min_order_value = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    max_discount = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)

    class Meta:
        db_table = 'promotions_campaign_discount'

    def __str__(self):
        return f"{self.campaign.name}: {self.discount_type} {self.discount_value}"