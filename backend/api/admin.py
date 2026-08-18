from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from api.accounts.models import User, Address
from api.catalog.models import (
    Category, Brand, Product, ProductAttribute, ProductAttributeValue,
    ProductVariant, ProductImage, PriceList, PriceListItem, CampaignBanner
)
from api.vendors.models import (
    Vendor, VendorUser, VendorAddress, VendorDocument, VendorBankAccount,
    VendorCommissionRule, VendorStatusHistory, VendorListing, SKU
)
from api.inventory.models import Warehouse, StockLevel, InventoryTransaction, StockReservation
from api.cart.models import Cart, CartItem
from api.orders.models import CustomerOrder, VendorOrder, OrderItem, OrderStatusHistory
from api.payments.models import PaymentGateway, Payment, PaymentTransaction, Refund, RefundItem
from api.returns.models import ReturnRequest, ReturnItem, ReturnReason, ReturnInspection
from api.shipping.models import Courier, Shipment, ShipmentItem, ShippingRate, TrackingEvent
from api.finance.models import Currency, JournalEntry, JournalEntryLine, Settlement, SettlementItem, Payout, PayoutItem
from api.invoices.models import CustomerInvoice, CustomerInvoiceItem, VendorInvoice, VendorInvoiceItem
from api.reviews.models import Review, ReviewImage
from api.promotions.models import Promotion, Coupon, CouponUsage, ScheduledDiscount, Campaign, CampaignDiscount
from api.support.models import Ticket, TicketMessage, TicketAttachment
from api.notifications.models import NotificationTemplate, Notification, NotificationPreference
from api.audit.models import AuditLog
from api.reporting.models import DailySalesAggregate, VendorDailySalesAggregate


class UserAdmin(BaseUserAdmin):
    ordering = ['email']
    list_display = ['email', 'first_name', 'last_name', 'role', 'is_active', 'is_staff', 'created_at']
    list_filter = ['role', 'is_active', 'is_staff']
    search_fields = ['email', 'first_name', 'last_name']
    fieldsets = (
        (None, {'fields': ('email', 'password')}),
        ('Personal info', {'fields': ('first_name', 'last_name', 'phone')}),
        ('Roles', {'fields': ('role', 'staff_role')}),
        ('Status', {'fields': ('is_active', 'is_staff', 'is_superuser', 'email_verified_at')}),
        ('2FA', {'fields': ('is_2fa_enabled',)}),
        ('Important dates', {'fields': ('last_login',)}),
    )
    add_fieldsets = (
        (None, {
            'classes': ('wide',),
            'fields': ('email', 'first_name', 'last_name', 'password1', 'password2'),
        }),
    )


admin.site.register(User, UserAdmin)

# Accounts
admin.site.register(Address)

# Catalog
@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ['name', 'slug', 'is_active', 'sort_order']
    prepopulated_fields = {'slug': ('name',)}


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ['name', 'category', 'brand', 'is_active']
    list_filter = ['category', 'brand', 'is_active']
    search_fields = ['name']
    prepopulated_fields = {'slug': ('name',)}


@admin.register(ProductVariant)
class ProductVariantAdmin(admin.ModelAdmin):
    list_display = ['product', 'sku_code', 'is_active']
    search_fields = ['product__name', 'sku_code']


# Vendors
@admin.register(Vendor)
class VendorAdmin(admin.ModelAdmin):
    list_display = ['name', 'status', 'commission_percent', 'created_at']
    list_filter = ['status']
    search_fields = ['name']


@admin.register(SKU)
class SKUAdmin(admin.ModelAdmin):
    list_display = ['sku_code', 'listing', 'mrp', 'selling_price', 'status']
    list_filter = ['status']
    search_fields = ['sku_code']


@admin.register(VendorListing)
class VendorListingAdmin(admin.ModelAdmin):
    list_display = ['vendor', 'product', 'status', 'is_featured']
    list_filter = ['status', 'is_featured']


# Orders
@admin.register(CustomerOrder)
class CustomerOrderAdmin(admin.ModelAdmin):
    list_display = ['order_number', 'customer', 'status', 'grand_total', 'placed_at']
    list_filter = ['status']
    search_fields = ['order_number', 'customer__email']


@admin.register(VendorOrder)
class VendorOrderAdmin(admin.ModelAdmin):
    list_display = ['vendor_order_number', 'vendor', 'status', 'vendor_total', 'net_payable']
    list_filter = ['status']


@admin.register(OrderItem)
class OrderItemAdmin(admin.ModelAdmin):
    list_display = ['product_name_snapshot', 'sku_code_snapshot', 'quantity', 'unit_price', 'line_total', 'status']


# Payments
@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = ['id', 'order', 'gateway', 'amount', 'status', 'created_at']
    list_filter = ['status', 'gateway']


@admin.register(Refund)
class RefundAdmin(admin.ModelAdmin):
    list_display = ['refund_number', 'payment', 'amount', 'status', 'created_at']
    list_filter = ['status']


# Inventory
@admin.register(StockLevel)
class StockLevelAdmin(admin.ModelAdmin):
    list_display = ['sku', 'warehouse', 'available_qty', 'reserved_qty', 'damaged_qty']


@admin.register(InventoryTransaction)
class InventoryTransactionAdmin(admin.ModelAdmin):
    list_display = ['sku', 'warehouse', 'transaction_type', 'quantity', 'balance_after', 'created_at']
    list_filter = ['transaction_type']
    readonly_fields = ['sku', 'warehouse', 'transaction_type', 'quantity', 'balance_after', 'created_at']


# Returns
@admin.register(ReturnRequest)
class ReturnRequestAdmin(admin.ModelAdmin):
    list_display = ['return_number', 'order', 'vendor_order', 'customer', 'status', 'created_at']
    list_filter = ['status']


# Finance
@admin.register(Settlement)
class SettlementAdmin(admin.ModelAdmin):
    list_display = ['settlement_number', 'vendor', 'period_start', 'period_end', 'net_payable', 'status']
    list_filter = ['status']


@admin.register(Payout)
class PayoutAdmin(admin.ModelAdmin):
    list_display = ['payout_number', 'vendor', 'amount', 'status', 'created_at']
    list_filter = ['status']


@admin.register(JournalEntry)
class JournalEntryAdmin(admin.ModelAdmin):
    list_display = ['entry_number', 'entry_date', 'reference_type', 'reference_id', 'memo']
    readonly_fields = ['entry_number', 'entry_date', 'reference_type', 'reference_id', 'memo']


# Reviews
@admin.register(Review)
class ReviewAdmin(admin.ModelAdmin):
    list_display = ['product', 'customer', 'rating', 'status', 'is_verified_purchase', 'created_at']
    list_filter = ['status', 'rating']


# Promotions
@admin.register(Coupon)
class CouponAdmin(admin.ModelAdmin):
    list_display = ['code', 'promotion', 'is_active']
    search_fields = ['code']


# Support
@admin.register(Ticket)
class TicketAdmin(admin.ModelAdmin):
    list_display = ['ticket_number', 'subject', 'status', 'priority', 'requester', 'assignee', 'created_at']
    list_filter = ['status', 'priority']


# Audit
@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = ['action', 'entity', 'entity_id', 'actor', 'created_at']
    list_filter = ['action', 'entity']
    readonly_fields = ['action', 'entity', 'entity_id', 'old_value', 'new_value', 'ip_address', 'actor', 'created_at']


# Notifications
@admin.register(NotificationTemplate)
class NotificationTemplateAdmin(admin.ModelAdmin):
    list_display = ['event', 'channel', 'is_active']


# Register remaining models
admin.site.register(Brand)
admin.site.register(ProductAttribute)
admin.site.register(ProductAttributeValue)
admin.site.register(ProductImage)
admin.site.register(PriceList)
admin.site.register(PriceListItem)
admin.site.register(CampaignBanner)
admin.site.register(VendorAddress)
admin.site.register(VendorDocument)
admin.site.register(VendorBankAccount)
admin.site.register(VendorCommissionRule)
admin.site.register(VendorStatusHistory)
admin.site.register(Warehouse)
admin.site.register(StockReservation)
admin.site.register(Cart)
admin.site.register(CartItem)
admin.site.register(PaymentGateway)
admin.site.register(PaymentTransaction)
admin.site.register(ReturnReason)
admin.site.register(ReturnItem)
admin.site.register(ReturnInspection)
admin.site.register(Courier)
admin.site.register(Shipment)
admin.site.register(ShipmentItem)
admin.site.register(ShippingRate)
admin.site.register(TrackingEvent)
admin.site.register(Currency)
admin.site.register(SettlementItem)
admin.site.register(PayoutItem)
admin.site.register(CustomerInvoice)
admin.site.register(CustomerInvoiceItem)
admin.site.register(VendorInvoice)
admin.site.register(VendorInvoiceItem)
admin.site.register(ReviewImage)
admin.site.register(Promotion)
admin.site.register(CouponUsage)
admin.site.register(ScheduledDiscount)
admin.site.register(Campaign)
admin.site.register(CampaignDiscount)
admin.site.register(TicketMessage)
admin.site.register(TicketAttachment)
admin.site.register(Notification)
admin.site.register(NotificationPreference)
admin.site.register(DailySalesAggregate)
admin.site.register(VendorDailySalesAggregate)