from django.urls import path
from rest_framework_simplejwt.views import (
    TokenObtainPairView, TokenRefreshView, TokenVerifyView
)

from . import views

urlpatterns = [
    # Health / Root
    path('', views.api_root, name='api-root'),
    path('health/', views.health_check, name='health-check'),

    # Auth
    path('auth/register/', views.RegisterView.as_view(), name='auth-register'),
    path('auth/login/', views.LoginView.as_view(), name='auth-login'),
    path('auth/staff-login/', views.StaffLoginView.as_view(), name='auth-staff-login'),
    path('auth/logout/', views.logout_view, name='auth-logout'),
    path('auth/token/', TokenObtainPairView.as_view(), name='token-obtain-pair'),
    path('auth/token/refresh/', TokenRefreshView.as_view(), name='token-refresh'),
    path('auth/password/change/', views.change_password_view, name='auth-password-change'),

    # Profile
    path('me/', views.MeView.as_view(), name='me'),
    path('me/addresses/', views.AddressListCreateView.as_view(), name='address-list-create'),
    path('me/addresses/<int:pk>/', views.AddressDetailView.as_view(), name='address-detail'),

    # Public Catalog
    path('categories/', views.CategoryListView.as_view(), name='category-list'),
    path('products/', views.ProductListView.as_view(), name='product-list'),
    path('products/<int:pk>/', views.ProductDetailView.as_view(), name='product-detail'),
    path('skus/', views.PublicSKUListView.as_view(), name='sku-list'),
    path('vendors/', views.VendorPublicListView.as_view(), name='vendor-list'),
    path('vendors/<int:pk>/', views.VendorPublicDetailView.as_view(), name='vendor-detail'),

    # Cart
    path('cart/', views.CartView.as_view(), name='cart'),
    path('cart/items/<int:item_id>/', views.CartItemView.as_view(), name='cart-item'),
    path('cart/migrate/', views.migrate_cart, name='cart-migrate'),

    # Checkout
    path('checkout/', views.CheckoutView.as_view(), name='checkout'),

    # Customer Orders
    path('orders/', views.CustomerOrderListView.as_view(), name='order-list'),
    path('orders/<int:pk>/', views.CustomerOrderDetailView.as_view(), name='order-detail'),
    path('orders/<int:pk>/cancel/', views.cancel_order, name='order-cancel'),
    path('orders/<int:pk>/returns/', views.request_return, name='order-return'),

    # Payments
    path('payments/', views.MyPaymentsListView.as_view(), name='payment-list'),
    path('orders/<int:pk>/payments/', views.initiate_payment, name='payment-initiate'),
    path('webhooks/payments/<str:gateway>/', views.payment_webhook, name='payment-webhook'),
    path('webhooks/gateway-callback/', views.gateway_redirect_callback, name='gateway-callback'),

    # Returns / Refunds
    path('returns/', views.MyReturnsListView.as_view(), name='return-list'),
    path('refunds/', views.MyRefundsListView.as_view(), name='refund-list'),

    # Reviews
    path('products/<int:product_id>/reviews/', views.ReviewListCreateView.as_view(), name='review-list-create'),

    # Vendor
    path('vendor/profile/', views.VendorProfileView.as_view(), name='vendor-profile'),
    path('vendor/users/', views.VendorUserListView.as_view(), name='vendor-users'),
    path('vendor/products/', views.VendorListingListView.as_view(), name='vendor-products'),
    path('vendor/products/<int:pk>/', views.VendorListingDetailView.as_view(), name='vendor-product-detail'),
    path('vendor/skus/', views.VendorSKUListView.as_view(), name='vendor-skus'),
    path('vendor/skus/<int:pk>/', views.VendorSKUDetailView.as_view(), name='vendor-sku-detail'),
    path('vendor/orders/', views.VendorOrdersListView.as_view(), name='vendor-orders'),

    # Admin
    path('admin/vendors/', views.AdminVendorListView.as_view(), name='admin-vendors'),
    path('admin/vendors/<int:pk>/approve/', views.admin_approve_vendor, name='admin-vendor-approve'),
    path('admin/vendors/<int:pk>/suspend/', views.admin_suspend_vendor, name='admin-vendor-suspend'),

    # Dashboards
    path('customer/dashboard/', views.customer_dashboard_view, name='customer-dashboard'),
    path('vendor/dashboard/', views.vendor_dashboard_view, name='vendor-dashboard'),
    path('admin/dashboard/', views.admin_dashboard_view, name='admin-dashboard'),
    path('admin/audit-logs/', views.admin_audit_logs, name='admin-audit-logs'),
]