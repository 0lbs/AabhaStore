from django.db import models


class Review(models.Model):
    """Product review with verified purchase flag."""

    class Status(models.TextChoices):
        PENDING = 'PENDING', 'Pending'
        APPROVED = 'APPROVED', 'Approved'
        REJECTED = 'REJECTED', 'Rejected'
        HIDDEN = 'HIDDEN', 'Hidden'

    product = models.ForeignKey('catalog.Product', on_delete=models.PROTECT, related_name='reviews')
    customer = models.ForeignKey('accounts.User', on_delete=models.PROTECT, related_name='reviews')
    vendor_order_item = models.ForeignKey(
        'orders.OrderItem', on_delete=models.SET_NULL,
        null=True, blank=True, related_name='reviews'
    )  # Links to delivered item for verified purchase
    rating = models.IntegerField()
    title = models.CharField(max_length=200, blank=True)
    body = models.TextField()
    is_verified_purchase = models.BooleanField(default=False)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'reviews_review'
        constraints = [
            models.UniqueConstraint(fields=['product', 'customer'], name='uq_product_customer_review'),
            models.CheckConstraint(
                condition=models.Q(rating__gte=1) & models.Q(rating__lte=5),
                name='ck_review_rating_range'
            ),
        ]
        indexes = [
            models.Index(fields=['product', 'status']),
        ]

    def __str__(self):
        return f"{self.rating}★ by {self.customer.email} on {self.product.name}"


class ReviewImage(models.Model):
    review = models.ForeignKey(Review, on_delete=models.CASCADE, related_name='images')
    image = models.ImageField(upload_to='review_images/', null=True, blank=True)
    image_key = models.CharField(max_length=500, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'reviews_review_image'

    def __str__(self):
        return f"Image for review {self.review_id}"