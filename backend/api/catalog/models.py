from django.db import models
from django.utils.text import slugify


class Category(models.Model):
    """Self-referencing category tree."""
    parent = models.ForeignKey(
        'self', on_delete=models.CASCADE, null=True, blank=True,
        related_name='children'
    )
    name = models.CharField(max_length=150)
    slug = models.SlugField(unique=True)
    image = models.ImageField(upload_to='categories/', null=True, blank=True)
    is_active = models.BooleanField(default=True)
    is_returnable = models.BooleanField(default=True)
    sort_order = models.IntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'catalog_category'
        ordering = ['sort_order', 'name']
        indexes = [
            models.Index(fields=['parent']),
            models.Index(fields=['is_active']),
        ]

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.name)
        super().save(*args, **kwargs)

    @property
    def full_path(self):
        path = [self.name]
        parent = self.parent
        while parent:
            path.insert(0, parent.name)
            parent = parent.parent
        return ' / '.join(path)


class Brand(models.Model):
    name = models.CharField(max_length=150)
    slug = models.SlugField(unique=True, blank=True)
    logo = models.ImageField(upload_to='brands/', null=True, blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'catalog_brand'

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.name)
        super().save(*args, **kwargs)


class Product(models.Model):
    """Global catalog product (e.g. 'Nike Air Max')."""
    category = models.ForeignKey(Category, on_delete=models.PROTECT, related_name='products')
    brand = models.ForeignKey(Brand, on_delete=models.PROTECT, related_name='products', null=True, blank=True)
    name = models.CharField(max_length=255)
    slug = models.SlugField(unique=True, blank=True)
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'catalog_product'
        indexes = [
            models.Index(fields=['category', 'is_active']),
            models.Index(fields=['name']),
        ]

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.name)
        super().save(*args, **kwargs)


class ProductAttribute(models.Model):
    """Attribute definition (Color, Size, Material)."""
    name = models.CharField(max_length=100, unique=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = 'catalog_product_attribute'

    def __str__(self):
        return self.name


class ProductAttributeValue(models.Model):
    """Attribute value (Black, Size 8)."""
    attribute = models.ForeignKey(ProductAttribute, on_delete=models.CASCADE, related_name='values')
    value = models.CharField(max_length=100)

    class Meta:
        db_table = 'catalog_product_attribute_value'
        constraints = [
            models.UniqueConstraint(fields=['attribute', 'value'], name='uq_attribute_value'),
        ]

    def __str__(self):
        return f"{self.attribute.name}: {self.value}"


class ProductVariant(models.Model):
    """Combination of attribute values (Black/Size 8)."""
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name='variants')
    attribute_values = models.ManyToManyField(ProductAttributeValue, related_name='variants')
    sku_code = models.CharField(max_length=100)  # Global display code, not purchasable
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'catalog_product_variant'

    def __str__(self):
        labels = ', '.join(v.value for v in self.attribute_values.all())
        return f"{self.product.name} ({labels})"

    @property
    def variant_label(self):
        return ', '.join(v.value for v in self.attribute_values.all())


class ProductImage(models.Model):
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name='images')
    variant = models.ForeignKey(ProductVariant, on_delete=models.CASCADE, null=True, blank=True, related_name='images')
    image = models.ImageField(upload_to='products/', null=True, blank=True)
    image_key = models.CharField(max_length=500, blank=True)  # S3 key when using S3
    sort_order = models.IntegerField(default=0)
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = 'catalog_product_image'
        ordering = ['sort_order']

    def __str__(self):
        return str(self.image) or self.image_key


class PriceList(models.Model):
    """Vendor price lists (Wholesale, Festive, Clearance)."""
    vendor = models.ForeignKey('vendors.Vendor', on_delete=models.CASCADE, related_name='price_lists')
    name = models.CharField(max_length=150)
    starts_at = models.DateTimeField(null=True, blank=True)
    ends_at = models.DateTimeField(null=True, blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'catalog_price_list'

    def __str__(self):
        return f"{self.vendor.name} - {self.name}"


class PriceListItem(models.Model):
    price_list = models.ForeignKey(PriceList, on_delete=models.CASCADE, related_name='items')
    sku = models.ForeignKey('vendors.SKU', on_delete=models.CASCADE, related_name='price_list_items')
    price = models.DecimalField(max_digits=12, decimal_places=2)
    min_quantity = models.IntegerField(null=True, blank=True)  # Bulk pricing tier

    class Meta:
        db_table = 'catalog_price_list_item'
        constraints = [
            models.UniqueConstraint(
                fields=['price_list', 'sku', 'min_quantity'],
                name='unique_price_list_sku_qty'
            ),
        ]

    def __str__(self):
        return f"{self.sku.sku_code} = {self.price}"


class CampaignBanner(models.Model):
    campaign = models.ForeignKey(
        'promotions.Campaign', on_delete=models.CASCADE,
        null=True, blank=True, related_name='banners'
    )
    image = models.ImageField(upload_to='banners/', null=True, blank=True)
    image_key = models.CharField(max_length=500, blank=True)
    link = models.URLField(null=True, blank=True)
    sort_order = models.IntegerField(default=0)
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = 'catalog_campaign_banner'
        ordering = ['sort_order']

    def __str__(self):
        return f"Banner {self.pk}"