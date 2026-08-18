from django.db import models


class Cart(models.Model):
    """Session or user-scoped shopping cart."""
    user = models.ForeignKey(
        'accounts.User', on_delete=models.CASCADE,
        null=True, blank=True, related_name='carts'
    )
    session_key = models.CharField(max_length=100, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'cart_cart'
        indexes = [
            models.Index(fields=['user']),
            models.Index(fields=['session_key']),
        ]

    def __str__(self):
        owner = self.user.email if self.user else self.session_key
        return f"Cart for {owner}"

    @property
    def item_count(self):
        return sum(item.quantity for item in self.items.all())


class CartItem(models.Model):
    cart = models.ForeignKey(Cart, on_delete=models.CASCADE, related_name='items')
    sku = models.ForeignKey('vendors.SKU', on_delete=models.CASCADE, related_name='cart_items')
    quantity = models.IntegerField(default=1)
    added_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'cart_cart_item'
        constraints = [
            models.UniqueConstraint(fields=['cart', 'sku'], name='uq_cart_sku'),
            models.CheckConstraint(
                condition=models.Q(quantity__gt=0),
                name='ck_cart_item_qty_positive',
            ),
        ]

    def __str__(self):
        return f"{self.quantity} x {self.sku.sku_code}"