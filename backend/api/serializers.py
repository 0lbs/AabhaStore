from rest_framework import serializers

from api.accounts.models import User, Address
from api.catalog.models import (
    Category, Brand, Product, ProductAttribute, ProductAttributeValue,
    ProductVariant, ProductImage, PriceList, PriceListItem
)
from api.vendors.models import (
    Vendor, VendorUser, VendorAddress, VendorDocument, VendorBankAccount,
    VendorListing, SKU
)
from api.orders.models import CustomerOrder, VendorOrder, OrderItem
from api.payments.models import Payment, Refund
from api.inventory.models import Warehouse, StockLevel
from api.returns.models import ReturnRequest
from api.reviews.models import Review


# ---------------------------------------------------------------------------
# Accounts
# ---------------------------------------------------------------------------

class UserSerializer(serializers.ModelSerializer):
    full_name = serializers.CharField(read_only=True)

    class Meta:
        model = User
        fields = [
            'id', 'email', 'first_name', 'last_name', 'full_name',
            'phone', 'role', 'email_verified_at', 'created_at',
        ]
        read_only_fields = ['id', 'email', 'role', 'email_verified_at', 'created_at']


class RegisterSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, min_length=8)

    class Meta:
        model = User
        fields = ['email', 'password', 'first_name', 'last_name', 'phone']

    def create(self, validated_data):
        password = validated_data.pop('password')
        user = User.objects.create_user(
            email=validated_data['email'],
            password=password,
            first_name=validated_data.get('first_name', ''),
            last_name=validated_data.get('last_name', ''),
            phone=validated_data.get('phone', ''),
            role=User.Role.CUSTOMER,
        )
        return user


class AddressSerializer(serializers.ModelSerializer):
    class Meta:
        model = Address
        fields = [
            'id', 'label', 'line1', 'line2', 'city', 'state',
            'postal_code', 'country', 'phone', 'is_default',
            'created_at', 'updated_at',
        ]
        read_only_fields = ['id', 'created_at', 'updated_at']


# ---------------------------------------------------------------------------
# Catalog
# ---------------------------------------------------------------------------

class CategorySerializer(serializers.ModelSerializer):
    children = serializers.SerializerMethodField()

    class Meta:
        model = Category
        fields = ['id', 'name', 'slug', 'image', 'is_active', 'is_returnable', 'sort_order', 'children']
        read_only_fields = ['id']

    def get_children(self, obj):
        if obj.children.exists():
            return CategorySerializer(obj.children.all(), many=True).data
        return []


class BrandSerializer(serializers.ModelSerializer):
    class Meta:
        model = Brand
        fields = ['id', 'name', 'slug', 'logo']
        read_only_fields = ['id']


class ProductAttributeValueSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProductAttributeValue
        fields = ['id', 'attribute', 'value']
        read_only_fields = ['id']


class ProductVariantSerializer(serializers.ModelSerializer):
    variant_label = serializers.CharField(read_only=True)
    attribute_values = ProductAttributeValueSerializer(many=True, read_only=True)

    class Meta:
        model = ProductVariant
        fields = ['id', 'sku_code', 'variant_label', 'attribute_values', 'is_active']
        read_only_fields = ['id']


class ProductImageSerializer(serializers.ModelSerializer):
    image_url = serializers.SerializerMethodField()

    class Meta:
        model = ProductImage
        fields = ['id', 'image', 'image_url', 'image_key', 'sort_order']
        read_only_fields = ['id']

    def get_image_url(self, obj):
        if obj.image:
            return obj.image.url
        return ''


class SKUSerializer(serializers.ModelSerializer):
    variant_label = serializers.CharField(source='variant.variant_label', read_only=True)
    product_name = serializers.CharField(source='product.name', read_only=True)
    vendor_name = serializers.CharField(source='vendor.name', read_only=True)
    available_stock = serializers.SerializerMethodField()
    listing_id = serializers.IntegerField(read_only=True)

    class Meta:
        model = SKU
        fields = [
            'id', 'sku_code', 'mrp', 'selling_price', 'tax_percent',
            'tax_inclusive', 'status', 'weight_grams', 'shipping_cost',
            'is_returnable', 'variant_label', 'product_name', 'vendor_name',
            'available_stock', 'listing_id',
        ]
        read_only_fields = ['id']

    def get_available_stock(self, obj):
        return sum(
            sl.available_qty for sl in StockLevel.objects.filter(sku=obj)
        )


class ProductSerializer(serializers.ModelSerializer):
    category_name = serializers.CharField(source='category.name', read_only=True)
    brand_name = serializers.CharField(source='brand.name', read_only=True, default='')
    variants = ProductVariantSerializer(many=True, read_only=True)
    images = ProductImageSerializer(many=True, read_only=True)
    min_price = serializers.SerializerMethodField()
    listings = serializers.SerializerMethodField()
    rating = serializers.SerializerMethodField()

    class Meta:
        model = Product
        fields = [
            'id', 'name', 'slug', 'description', 'category', 'category_name',
            'brand', 'brand_name', 'variants', 'images', 'is_active',
            'min_price', 'listings', 'rating', 'created_at', 'updated_at',
        ]
        read_only_fields = ['id', 'created_at', 'updated_at']

    def get_min_price(self, obj):
        from api.vendors.models import SKU
        from api.vendors.models import VendorListing
        price = (
            SKU.objects.filter(
                listing__product=obj,
                listing__status=VendorListing.Status.ACTIVE,
                status=SKU.Status.ACTIVE,
            ).order_by('selling_price').values_list('selling_price', flat=True).first()
        )
        return str(price) if price else None

    def get_rating(self, obj):
        reviews = obj.reviews.filter(status=Review.Status.APPROVED)
        if not reviews.exists():
            return None
        total = sum(r.rating for r in reviews)
        return round(total / reviews.count(), 1)

    def get_listings(self, obj):
        from api.vendors.models import VendorListing
        listings = VendorListing.objects.filter(product=obj, status=VendorListing.Status.ACTIVE)
        data = []
        for listing in listings:
            data.append({
                'id': listing.id,
                'vendor_id': listing.vendor_id,
                'vendor_name': listing.vendor.name,
                'is_featured': listing.is_featured,
            })
        return data


# ---------------------------------------------------------------------------
# Vendors
# ---------------------------------------------------------------------------

class VendorSerializer(serializers.ModelSerializer):
    class Meta:
        model = Vendor
        fields = [
            'id', 'name', 'slug', 'description', 'logo', 'logo_key',
            'status', 'commission_percent', 'shipping_strategy',
            'free_shipping_threshold', 'return_shipping_bearer',
            'refund_policy', 'settlement_period', 'min_payout_threshold',
            'cancellation_window_hours', 'return_window_days',
            'tax_remittance', 'invoice_prefix', 'invoice_suffix',
            'order_prefix', 'order_suffix', 'created_at',
        ]
        read_only_fields = ['id', 'status', 'created_at']


class VendorUserSerializer(serializers.ModelSerializer):
    user_email = serializers.CharField(source='user.email', read_only=True)
    user_name = serializers.SerializerMethodField()

    class Meta:
        model = VendorUser
        fields = ['id', 'user', 'user_email', 'user_name', 'role', 'is_active', 'created_at']
        read_only_fields = ['id', 'created_at']

    def get_user_name(self, obj):
        return obj.user.full_name


class VendorListingSerializer(serializers.ModelSerializer):
    product_name = serializers.CharField(source='product.name', read_only=True)
    vendor_name = serializers.CharField(source='vendor.name', read_only=True)
    skus = SKUSerializer(many=True, read_only=True)

    class Meta:
        model = VendorListing
        fields = [
            'id', 'vendor', 'vendor_name', 'product', 'product_name',
            'status', 'is_featured', 'flag_reason', 'skus',
            'created_at', 'updated_at',
        ]
        read_only_fields = ['id', 'created_at', 'updated_at']


# ---------------------------------------------------------------------------
# Orders
# ---------------------------------------------------------------------------

class OrderItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = OrderItem
        fields = [
            'id', 'product_name_snapshot', 'variant_label_snapshot',
            'sku_code_snapshot', 'unit_price', 'mrp', 'discount_amount',
            'tax_amount', 'tax_percent', 'shipping_amount', 'quantity',
            'line_total', 'status',
        ]
        read_only_fields = ['id']


class VendorOrderSerializer(serializers.ModelSerializer):
    vendor_name = serializers.CharField(source='vendor.name', read_only=True)
    items = OrderItemSerializer(many=True, read_only=True)

    class Meta:
        model = VendorOrder
        fields = [
            'id', 'vendor_order_number', 'vendor', 'vendor_name', 'status',
            'items_subtotal', 'discount_total', 'tax_total', 'shipping_total',
            'vendor_total', 'commission_amount', 'gateway_fee_amount',
            'net_payable', 'items', 'created_at', 'updated_at',
        ]
        read_only_fields = ['id', 'created_at', 'updated_at']


class CustomerOrderSerializer(serializers.ModelSerializer):
    vendororders = VendorOrderSerializer(many=True, read_only=True)

    class Meta:
        model = CustomerOrder
        fields = [
            'id', 'order_number', 'status', 'currency',
            'items_subtotal', 'discount_total', 'tax_total',
            'shipping_total', 'grand_total',
            'billing_address_snapshot', 'shipping_address_snapshot',
            'vendororders', 'placed_at', 'updated_at',
        ]
        read_only_fields = ['id', 'placed_at', 'updated_at']


# ---------------------------------------------------------------------------
# Payments
# ---------------------------------------------------------------------------

class PaymentSerializer(serializers.ModelSerializer):
    class Meta:
        model = Payment
        fields = [
            'id', 'gateway', 'amount', 'status', 'gateway_payment_id',
            'idempotency_key', 'created_at', 'updated_at',
        ]
        read_only_fields = ['id', 'amount', 'status', 'created_at', 'updated_at']


class RefundSerializer(serializers.ModelSerializer):
    class Meta:
        model = Refund
        fields = [
            'id', 'refund_number', 'amount', 'reason', 'status',
            'gateway_refund_id', 'created_at', 'updated_at',
        ]
        read_only_fields = ['id', 'created_at', 'updated_at']


# ---------------------------------------------------------------------------
# Inventory
# ---------------------------------------------------------------------------

class WarehouseSerializer(serializers.ModelSerializer):
    class Meta:
        model = Warehouse
        fields = [
            'id', 'vendor', 'name', 'address_line1', 'address_line2',
            'city', 'state', 'postal_code', 'country', 'is_active',
            'created_at',
        ]
        read_only_fields = ['id', 'created_at']


class StockLevelSerializer(serializers.ModelSerializer):
    sku_code = serializers.CharField(source='sku.sku_code', read_only=True)
    warehouse_name = serializers.CharField(source='warehouse.name', read_only=True)

    class Meta:
        model = StockLevel
        fields = [
            'id', 'sku', 'sku_code', 'warehouse', 'warehouse_name',
            'available_qty', 'reserved_qty', 'damaged_qty', 'updated_at',
        ]
        read_only_fields = ['id', 'updated_at']


# ---------------------------------------------------------------------------
# Returns
# ---------------------------------------------------------------------------

class ReturnRequestSerializer(serializers.ModelSerializer):
    class Meta:
        model = ReturnRequest
        fields = [
            'id', 'return_number', 'order', 'vendor_order', 'customer',
            'reason', 'status', 'customer_notes', 'created_at', 'updated_at',
        ]
        read_only_fields = ['id', 'return_number', 'created_at', 'updated_at']


# ---------------------------------------------------------------------------
# Reviews
# ---------------------------------------------------------------------------

class ReviewSerializer(serializers.ModelSerializer):
    customer_name = serializers.CharField(source='customer.full_name', read_only=True)

    class Meta:
        model = Review
        fields = [
            'id', 'product', 'customer', 'customer_name', 'rating',
            'title', 'body', 'is_verified_purchase', 'status', 'created_at',
        ]
        read_only_fields = ['id', 'customer', 'is_verified_purchase', 'status', 'created_at']

    def create(self, validated_data):
        validated_data['customer'] = self.context['request'].user
        return super().create(validated_data)