from django.contrib.auth.password_validation import validate_password
from django.db import DatabaseError, connection, transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import generics, status
from rest_framework.decorators import api_view, permission_classes, authentication_classes
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from django.core.exceptions import ValidationError
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.tokens import RefreshToken


class FlexiblePageNumberPagination(PageNumberPagination):
    """Page-number pagination that honours a ?page_size= query parameter."""
    page_size = 20
    page_size_query_param = 'page_size'
    max_page_size = 200

from api.serializers import (
    UserSerializer, RegisterSerializer, AddressSerializer,
    CategorySerializer, ProductSerializer, SKUSerializer,
    VendorSerializer, VendorUserSerializer, VendorListingSerializer,
    CustomerOrderSerializer, PaymentSerializer, RefundSerializer,
    StockLevelSerializer, ReturnRequestSerializer, ReviewSerializer,
)
from api.permissions import (
    IsCustomer, IsVendorUser, IsVendorOwner, IsVendorManager,
    IsVendorInventory, IsVendorFinance, IsAdmin, IsFinanceAdmin,
)
from api import services
from api.cart.models import Cart, CartItem
from api.inventory.models import Warehouse, StockLevel
from api.orders.models import CustomerOrder, VendorOrder, OrderItem
from api.payments.models import Payment, Refund
from api.returns.models import ReturnRequest, ReturnReason
from api.reviews.models import Review
from api.vendors.models import (
    Vendor, VendorUser, VendorListing, SKU
)
from api.accounts.models import User, Address


# ---------------------------------------------------------------------------
# Health / Root
# ---------------------------------------------------------------------------

@api_view(['GET'])
@authentication_classes([])
@permission_classes([AllowAny])
def api_root(request):
    return Response({
        'name': 'AabhaStore Marketplace API',
        'version': 'v1',
        'status': 'ok',
    })


@api_view(['GET'])
@authentication_classes([])
@permission_classes([AllowAny])
def health_check(request):
    try:
        with connection.cursor() as cursor:
            cursor.execute('SELECT 1')
    except DatabaseError:
        return Response({'status': 'error', 'database': 'unavailable'}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
    return Response({'status': 'ok', 'database': 'available'})


# ---------------------------------------------------------------------------
# Auth
# ---------------------------------------------------------------------------

class RegisterView(generics.CreateAPIView):
    serializer_class = RegisterSerializer
    authentication_classes = []
    permission_classes = [AllowAny]

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        # Generate tokens
        refresh = RefreshToken.for_user(user)
        return Response({
            'user': UserSerializer(user).data,
            'access_token': str(refresh.access_token),
            'refresh_token': str(refresh),
        }, status=status.HTTP_201_CREATED)


class LoginView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'login'

    def post(self, request):
        email = request.data.get('email', '').lower().strip()
        password = request.data.get('password', '')

        user = User.objects.filter(email=email).first()
        if not user or not user.check_password(password):
            return Response(
                {'detail': 'Invalid email or password', 'code': 'INVALID_CREDENTIALS'},
                status=status.HTTP_401_UNAUTHORIZED,
            )
        if not user.is_active:
            return Response(
                {'detail': 'Account is deactivated', 'code': 'ACCOUNT_INACTIVE'},
                status=status.HTTP_403_FORBIDDEN,
            )

        refresh = RefreshToken.for_user(user)
        return Response({
            'user': UserSerializer(user).data,
            'access_token': str(refresh.access_token),
            'refresh_token': str(refresh),
        })


class StaffLoginView(APIView):
    """Separate, more secure login for staff/admin."""
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'login'

    def post(self, request):
        email = request.data.get('email', '').lower().strip()
        password = request.data.get('password', '')

        user = User.objects.filter(email=email).first()
        if not user or not user.check_password(password):
            return Response(
                {'detail': 'Invalid email or password', 'code': 'INVALID_CREDENTIALS'},
                status=status.HTTP_401_UNAUTHORIZED,
            )
        if not user.is_admin:
            return Response(
                {'detail': 'Staff access required', 'code': 'STAFF_ONLY'},
                status=status.HTTP_403_FORBIDDEN,
            )
        if not user.is_active:
            return Response(
                {'detail': 'Account is deactivated', 'code': 'ACCOUNT_INACTIVE'},
                status=status.HTTP_403_FORBIDDEN,
            )

        refresh = RefreshToken.for_user(user)
        return Response({
            'user': UserSerializer(user).data,
            'access_token': str(refresh.access_token),
            'refresh_token': str(refresh),
        })


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def logout_view(request):
    """Logout - blacklist the provided refresh token."""
    try:
        refresh_token = request.data.get('refresh_token')
        if refresh_token:
            token = RefreshToken(refresh_token)
            token.blacklist()
    except Exception:
        pass  # Token already invalid/expired
    return Response({'detail': 'Successfully logged out'})


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def change_password_view(request):
    current_password = request.data.get('current_password', '')
    new_password = request.data.get('new_password', '')
    if not current_password or not new_password:
        return Response(
            {'detail': 'Current and new passwords are required', 'code': 'PASSWORDS_REQUIRED'},
            status=status.HTTP_400_BAD_REQUEST,
        )
    if not request.user.check_password(current_password):
        return Response(
            {'detail': 'Current password is incorrect', 'code': 'INVALID_CURRENT_PASSWORD'},
            status=status.HTTP_400_BAD_REQUEST,
        )
    try:
        validate_password(new_password, request.user)
    except ValidationError as exc:
        return Response(
            {'detail': exc.messages, 'code': 'INVALID_NEW_PASSWORD'},
            status=status.HTTP_400_BAD_REQUEST,
        )
    request.user.set_password(new_password)
    request.user.save(update_fields=['password', 'updated_at'])
    return Response({'detail': 'Password changed successfully'})


# ---------------------------------------------------------------------------
# Profile & Addresses
# ---------------------------------------------------------------------------

class MeView(generics.RetrieveUpdateAPIView):
    serializer_class = UserSerializer
    permission_classes = [IsAuthenticated]

    def get_object(self):
        return self.request.user


class AddressListCreateView(generics.ListCreateAPIView):
    serializer_class = AddressSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return Address.objects.filter(user=self.request.user)

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)


class AddressDetailView(generics.RetrieveUpdateDestroyAPIView):
    serializer_class = AddressSerializer
    permission_classes = [IsAuthenticated]
    http_method_names = ['get', 'put', 'patch', 'delete']

    def get_queryset(self):
        return Address.objects.filter(user=self.request.user)


# ---------------------------------------------------------------------------
# Public Catalog
# ---------------------------------------------------------------------------

class CategoryListView(generics.ListAPIView):
    serializer_class = CategorySerializer
    authentication_classes = []
    permission_classes = [AllowAny]

    def get_queryset(self):
        from api.catalog.models import Category
        return Category.objects.filter(parent__isnull=True, is_active=True)


class ProductListView(generics.ListAPIView):
    serializer_class = ProductSerializer
    authentication_classes = []
    permission_classes = [AllowAny]
    pagination_class = FlexiblePageNumberPagination

    def get_queryset(self):
        from api.catalog.models import Product
        from api.vendors.models import VendorListing
        qs = Product.objects.filter(
            is_active=True,
            vendor_listings__status=VendorListing.Status.ACTIVE,
            vendor_listings__skus__status=SKU.Status.ACTIVE,
        ).distinct()

        category = self.request.query_params.get('category')
        if category:
            qs = qs.filter(category_id=category)

        brand = self.request.query_params.get('brand')
        if brand:
            qs = qs.filter(brand_id=brand)

        search = self.request.query_params.get('search') or self.request.query_params.get('q')
        if search:
            from django.db.models import Q
            qs = qs.filter(
                Q(name__icontains=search) |
                Q(description__icontains=search) |
                Q(brand__name__icontains=search) |
                Q(category__name__icontains=search)
            )

        sort = self.request.query_params.get('sort')
        if sort == 'price_low':
            qs = qs.order_by('vendor_listings__skus__selling_price')
        elif sort == 'price_high':
            qs = qs.order_by('-vendor_listings__skus__selling_price')
        elif sort == 'newest':
            qs = qs.order_by('-created_at')

        return qs


class ProductDetailView(generics.RetrieveAPIView):
    serializer_class = ProductSerializer
    authentication_classes = []
    permission_classes = [AllowAny]

    def get_queryset(self):
        from api.catalog.models import Product
        return Product.objects.filter(is_active=True)


class VendorPublicListView(generics.ListAPIView):
    serializer_class = VendorSerializer
    authentication_classes = []
    permission_classes = [AllowAny]

    def get_queryset(self):
        return Vendor.objects.filter(status=Vendor.Status.ACTIVE)


class VendorPublicDetailView(generics.RetrieveAPIView):
    serializer_class = VendorSerializer
    authentication_classes = []
    permission_classes = [AllowAny]

    def get_queryset(self):
        return Vendor.objects.filter(status=Vendor.Status.ACTIVE)


class PublicSKUListView(generics.ListAPIView):
    serializer_class = SKUSerializer
    authentication_classes = []
    permission_classes = [AllowAny]

    def get_queryset(self):
        from api.vendors.models import VendorListing
        qs = SKU.objects.filter(
            status=SKU.Status.ACTIVE,
            listing__status=VendorListing.Status.ACTIVE,
        )
        product_id = self.request.query_params.get('product_id')
        if product_id:
            qs = qs.filter(listing__product_id=product_id)
        vendor_id = self.request.query_params.get('vendor_id')
        if vendor_id:
            qs = qs.filter(listing__vendor_id=vendor_id)
        return qs


# ---------------------------------------------------------------------------
# Cart
# ---------------------------------------------------------------------------

class CartView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        cart = services.get_cart_for_user(request.user)
        items = []
        for item in cart.items.select_related('sku__listing__product', 'sku__variant').all():
            items.append({
                'id': item.id,
                'sku_id': item.sku_id,
                'sku_code': item.sku.sku_code,
                'product_name': item.sku.product_name_snapshot,
                'variant_label': item.sku.variant_label_snapshot,
                'price': str(item.sku.selling_price),
                'quantity': item.quantity,
                'line_total': str(item.sku.selling_price * item.quantity),
            })
        return Response({'items': items, 'item_count': cart.item_count})

    def post(self, request):
        sku_id = request.data.get('sku_id')
        quantity = int(request.data.get('quantity', 1))

        sku = get_object_or_404(SKU, pk=sku_id)
        cart = services.get_cart_for_user(request.user)
        try:
            cart_item = services.add_item_to_cart(cart, sku, quantity)
            return Response({
                'id': cart_item.id,
                'sku_id': sku.id,
                'quantity': cart_item.quantity,
            }, status=status.HTTP_201_CREATED)
        except services.CartError as e:
            return Response({'detail': str(e), 'code': 'CART_ERROR'}, status=status.HTTP_400_BAD_REQUEST)


class CartItemView(APIView):
    permission_classes = [IsAuthenticated]

    def get_cart_item(self, request, item_id):
        cart = services.get_cart_for_user(request.user)
        return get_object_or_404(CartItem, pk=item_id, cart=cart)

    def patch(self, request, item_id):
        cart_item = self.get_cart_item(request, item_id)
        quantity = int(request.data.get('quantity', cart_item.quantity))
        try:
            services.update_cart_item(cart_item, quantity)
            return Response({'id': cart_item.id, 'quantity': cart_item.quantity})
        except services.CartError as e:
            return Response({'detail': str(e), 'code': 'CART_ERROR'}, status=status.HTTP_400_BAD_REQUEST)

    def delete(self, request, item_id):
        cart_item = self.get_cart_item(request, item_id)
        cart_item.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def migrate_cart(request):
    """Merge session/guest cart with authenticated user's cart."""
    session_key = request.data.get('session_key', '')
    cart = services.migrate_guest_cart_to_user(session_key, request.user)
    return Response({'detail': 'Cart merged successfully', 'merged': cart is not None})


# ---------------------------------------------------------------------------
# Checkout
# ---------------------------------------------------------------------------

class CheckoutView(APIView):
    permission_classes = [IsCustomer]

    def post(self, request):
        shipping_address = request.data.get('shipping_address')
        billing_address = request.data.get('billing_address', shipping_address)
        coupon_code = request.data.get('coupon_code')

        if not shipping_address:
            return Response(
                {'detail': 'Shipping address is required', 'code': 'SHIPPING_REQUIRED'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        cart = services.get_cart_for_user(request.user)
        try:
            order = services.checkout(
                request.user, cart, shipping_address,
                billing_address=billing_address, coupon_code=coupon_code,
            )
            return Response({
                'order_id': order.id,
                'order_number': order.order_number,
                'grand_total': str(order.grand_total),
                'status': order.status,
            }, status=status.HTTP_201_CREATED)
        except services.CheckoutError as e:
            return Response({'detail': str(e), 'code': 'CHECKOUT_ERROR'}, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({'detail': 'Checkout failed: ' + str(e), 'code': 'CHECKOUT_ERROR'}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


# ---------------------------------------------------------------------------
# Orders (Customer)
# ---------------------------------------------------------------------------

class CustomerOrderListView(generics.ListAPIView):
    serializer_class = CustomerOrderSerializer
    permission_classes = [IsCustomer]

    def get_queryset(self):
        return CustomerOrder.objects.filter(customer=self.request.user).prefetch_related(
            'vendororders__items'
        )


class CustomerOrderDetailView(generics.RetrieveAPIView):
    serializer_class = CustomerOrderSerializer
    permission_classes = [IsCustomer]

    def get_object(self):
        order = get_object_or_404(
            CustomerOrder,
            pk=self.kwargs['pk'],
            customer=self.request.user,
        )
        return order


@api_view(['POST'])
@permission_classes([IsCustomer])
def cancel_order(request, pk):
    order = get_object_or_404(CustomerOrder, pk=pk, customer=request.user)
    item_ids = request.data.get('item_ids', [])
    reason = request.data.get('reason', '')

    if not order.can_cancel():
        return Response(
            {'detail': 'Order cannot be cancelled', 'code': 'CANCELLATION_NOT_ALLOWED'},
            status=status.HTTP_400_BAD_REQUEST,
        )

    items_with_qty = []
    if item_ids:
        order_items = OrderItem.objects.filter(pk__in=item_ids, vendor_order__customer_order=order)
        for item in order_items:
            items_with_qty.append((item, item.quantity))
    else:
        for vendor_order in order.vendororders.all():
            for item in vendor_order.items.all():
                items_with_qty.append((item, item.quantity))

    try:
        services.cancel_order_items(order, items_with_qty, request.user, reason)
        return Response({'detail': 'Order cancelled successfully'})
    except services.CancellationError as e:
        return Response({'detail': str(e), 'code': 'CANCELL_ERROR'}, status=status.HTTP_400_BAD_REQUEST)


class MyReturnsListView(generics.ListAPIView):
    serializer_class = ReturnRequestSerializer
    permission_classes = [IsCustomer]

    def get_queryset(self):
        return ReturnRequest.objects.filter(customer=self.request.user)


@api_view(['POST'])
@permission_classes([IsCustomer])
def request_return(request, pk):
    order = get_object_or_404(CustomerOrder, pk=pk, customer=request.user)
    if not order.can_request_return():
        return Response(
            {'detail': 'Returns not allowed for this order', 'code': 'RETURN_NOT_ALLOWED'},
            status=status.HTTP_400_BAD_REQUEST,
        )

    from api.returns.models import ReturnRequest, ReturnItem, ReturnReason, ReturnStatusHistory

    with transaction.atomic():
        vendor_order_id = request.data.get('vendor_order_id')
        vendor_order = get_object_or_404(VendorOrder, pk=vendor_order_id, customer_order=order)

        reason_id = request.data.get('reason_id')
        reason = get_object_or_404(ReturnReason, pk=reason_id)
        customer_notes = request.data.get('notes', '')

        return_request = ReturnRequest.objects.create(
            return_number=services._generate_return_number(),
            order=order,
            vendor_order=vendor_order,
            customer=request.user,
            reason=reason,
            status=ReturnRequest.Status.REQUESTED,
            customer_notes=customer_notes,
        )

        items_data = request.data.get('items', [])
        for item_data in items_data:
            order_item = get_object_or_404(OrderItem, pk=item_data['order_item_id'], vendor_order=vendor_order)
            qty = int(item_data['quantity'])
            ReturnItem.objects.create(
                return_request=return_request,
                order_item=order_item,
                quantity=qty,
                refund_amount=order_item.line_total / order_item.quantity * qty,
            )

        return Response({'id': return_request.id, 'return_number': return_request.return_number}, status=status.HTTP_201_CREATED)


# ---------------------------------------------------------------------------
# Payments (Customer)
# ---------------------------------------------------------------------------

class MyPaymentsListView(generics.ListAPIView):
    serializer_class = PaymentSerializer
    permission_classes = [IsCustomer]

    def get_queryset(self):
        return Payment.objects.filter(order__customer=self.request.user)


@api_view(['POST'])
@permission_classes([IsCustomer])
def initiate_payment(request, pk):
    """Initiate a payment for an order."""
    order = get_object_or_404(CustomerOrder, pk=pk, customer=request.user)
    gateway = request.data.get('gateway', 'RAZORPAY')
    existing = Payment.objects.filter(order=order, status__in=['INITIATED', 'PENDING']).first()

    if existing:
        return Response({
            'payment_id': existing.id,
            'idempotency_key': existing.idempotency_key,
            'amount': str(existing.amount),
        })

    payment = Payment.objects.create(
        order=order,
        gateway=gateway,
        amount=order.grand_total,
    )
    return Response({
        'payment_id': payment.id,
        'idempotency_key': payment.idempotency_key,
        'amount': str(payment.amount),
    }, status=status.HTTP_201_CREATED)


@api_view(['POST'])
@permission_classes([AllowAny])
def payment_webhook(request, gateway):
    """Payment webhook - mocked for development."""
    payload = request.data
    gateway_payment_id = payload.get('payment_id', payload.get('id', ''))
    status_val = payload.get('status', '').upper()
    payment_id = payload.get('order_id', '')

    # Find payment by gateway_payment_id
    payment = Payment.objects.filter(gateway_payment_id=gateway_payment_id).first()
    if not payment and payment_id:
        payment = Payment.objects.filter(idempotency_key=payment_id).first()

    if not payment:
        return Response({'detail': 'Payment not found'}, status=status.HTTP_404_NOT_FOUND)

    # Verify amount before trusting webhook
    if payload.get('amount') and payment.amount != payload['amount']:
        return Response({'detail': 'Amount mismatch'}, status=status.HTTP_400_BAD_REQUEST)

    if status_val in ('CAPTURED', 'PAID', 'SUCCESS', 'COMPLETED'):
        services.process_payment_success(payment, gateway_payment_id)
    elif status_val in ('FAILED', 'AUTHORIZATION_FAILED'):
        services.mark_payment_failed(payment, payload.get('error_description', 'Payment failed'))

    return Response({'detail': 'OK'})


@api_view(['POST'])
@permission_classes([AllowAny])
def gateway_redirect_callback(request):
    """Payment gateway redirect callback (mocked for dev)."""
    return Response({'detail': 'Callback received'})


# ---------------------------------------------------------------------------
# Refunds (Customer)
# ---------------------------------------------------------------------------

class MyRefundsListView(generics.ListAPIView):
    serializer_class = RefundSerializer
    permission_classes = [IsCustomer]

    def get_queryset(self):
        return Refund.objects.filter(payment__order__customer=self.request.user)


# ---------------------------------------------------------------------------
# Reviews
# ---------------------------------------------------------------------------

class ReviewListCreateView(generics.ListCreateAPIView):
    serializer_class = ReviewSerializer

    def get_permissions(self):
        if self.request.method == 'GET':
            return [AllowAny()]
        return [IsAuthenticated()]

    def get_queryset(self):
        return Review.objects.filter(status=Review.Status.APPROVED).select_related('customer')

    def perform_create(self, serializer):
        product_id = self.kwargs.get('product_id')
        user = self.request.user

        # Verify purchase
        purchased = OrderItem.objects.filter(
            sku__product_id=product_id,
            vendor_order__customer_order__customer=user,
            vendor_order__customer_order__status__in=['DELIVERED', 'COMPLETED'],
        ).exists()

        if not purchased:
            return Response(
                {'detail': 'Only verified purchasers can review', 'code': 'VERIFIED_ONLY'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Check for existing review
        if Review.objects.filter(product_id=product_id, customer=user).exists():
            return Response(
                {'detail': 'You already reviewed this product', 'code': 'REVIEW_EXISTS'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        serializer.save(
            customer=user,
            is_verified_purchase=True,
            status=Review.Status.PENDING,
        )


# ---------------------------------------------------------------------------
# Vendor Views
# ---------------------------------------------------------------------------

class VendorProfileView(generics.RetrieveUpdateAPIView):
    serializer_class = VendorSerializer
    permission_classes = [IsVendorUser]

    def get_object(self):
        membership = self.request.user.vendor_memberships.filter(is_active=True).first()
        if not membership:
            from rest_framework.exceptions import NotFound
            raise NotFound('No vendor association found')
        return membership.vendor


class VendorUserListView(generics.ListCreateAPIView):
    serializer_class = VendorUserSerializer
    permission_classes = [IsVendorOwner]

    def get_queryset(self):
        membership = self.request.user.vendor_memberships.filter(is_active=True).first()
        return VendorUser.objects.filter(vendor=membership.vendor)

    def perform_create(self, serializer):
        membership = self.request.user.vendor_memberships.filter(is_active=True).first()
        serializer.save(vendor=membership.vendor)


class VendorListingListView(generics.ListCreateAPIView):
    serializer_class = VendorListingSerializer
    permission_classes = [IsVendorManager]

    def get_queryset(self):
        membership = self.request.user.vendor_memberships.filter(is_active=True).first()
        return VendorListing.objects.filter(vendor=membership.vendor).select_related('product')

    def perform_create(self, serializer):
        membership = self.request.user.vendor_memberships.filter(is_active=True).first()
        # Auto-activate if vendor KYC is complete
        serializer.save(vendor=membership.vendor)


class VendorListingDetailView(generics.RetrieveUpdateDestroyAPIView):
    serializer_class = VendorListingSerializer
    permission_classes = [IsVendorManager]

    def get_queryset(self):
        membership = self.request.user.vendor_memberships.filter(is_active=True).first()
        return VendorListing.objects.filter(vendor=membership.vendor)


class VendorSKUListView(generics.ListCreateAPIView):
    serializer_class = SKUSerializer
    permission_classes = [IsVendorManager]

    def get_queryset(self):
        membership = self.request.user.vendor_memberships.filter(is_active=True).first()
        return SKU.objects.filter(listing__vendor=membership.vendor)


class VendorSKUDetailView(generics.RetrieveUpdateAPIView):
    serializer_class = SKUSerializer
    permission_classes = [IsVendorManager]

    def get_queryset(self):
        membership = self.request.user.vendor_memberships.filter(is_active=True).first()
        return SKU.objects.filter(listing__vendor=membership.vendor)


class VendorOrdersListView(generics.ListAPIView):
    serializer_class = CustomerOrderSerializer
    permission_classes = [IsVendorUser]

    def get_queryset(self):
        membership = self.request.user.vendor_memberships.filter(is_active=True).first()
        return CustomerOrder.objects.filter(
            vendororders__vendor=membership.vendor,
        ).prefetch_related('vendororders__items')


# ---------------------------------------------------------------------------
# Admin Views
# ---------------------------------------------------------------------------

class AdminVendorListView(generics.ListAPIView):
    serializer_class = VendorSerializer
    permission_classes = [IsAdmin]

    def get_queryset(self):
        return Vendor.objects.all()


@api_view(['POST'])
@permission_classes([IsAdmin])
def admin_approve_vendor(request, pk):
    vendor = get_object_or_404(Vendor, pk=pk)
    vendor.status = vendor.Status.ACTIVE
    vendor.save(update_fields=['status', 'updated_at'])

    from api.vendors.models import VendorStatusHistory
    VendorStatusHistory.objects.create(
        vendor=vendor,
        previous_status='PENDING',
        new_status='ACTIVE',
        changed_by=request.user,
        reason='KYC approved',
    )
    return Response({'detail': f'Vendor {vendor.name} approved'})


@api_view(['POST'])
@permission_classes([IsAdmin])
def admin_suspend_vendor(request, pk):
    vendor = get_object_or_404(Vendor, pk=pk)
    reason = request.data.get('reason', '')

    previous = vendor.status
    vendor.status = vendor.Status.SUSPENDED
    vendor.save(update_fields=['status', 'updated_at'])

    from api.vendors.models import VendorStatusHistory
    VendorStatusHistory.objects.create(
        vendor=vendor,
        previous_status=previous,
        new_status='SUSPENDED',
        changed_by=request.user,
        reason=reason,
    )
    return Response({'detail': f'Vendor {vendor.name} suspended'})


# ---------------------------------------------------------------------------
# Dashboards
# ---------------------------------------------------------------------------

@api_view(['GET'])
@permission_classes([IsCustomer])
def customer_dashboard_view(request):
    orders_count = CustomerOrder.objects.filter(customer=request.user).count()
    returns_count = ReturnRequest.objects.filter(customer=request.user).count()
    recent_orders = (
        CustomerOrder.objects.filter(customer=request.user)
        .order_by('-placed_at')[:10]
        .values('id', 'order_number', 'status', 'grand_total', 'placed_at')
    )
    return Response({
        'orders_count': orders_count,
        'returns_count': returns_count,
        'recent_orders': list(recent_orders),
    })


@api_view(['GET'])
@permission_classes([IsVendorUser])
def vendor_dashboard_view(request):
    membership = request.user.vendor_memberships.filter(is_active=True).first()
    if not membership:
        return Response({'detail': 'No vendor found'}, status=404)

    vendor = membership.vendor
    from django.db.models import Sum
    sales = VendorOrder.objects.filter(
        vendor=vendor,
        status__in=['CONFIRMED', 'PROCESSING', 'SHIPPED', 'DELIVERED', 'COMPLETED'],
    ).aggregate(
        total=Sum('vendor_total'),
        commission=Sum('commission_amount'),
        net=Sum('net_payable'),
    )

    orders_count = VendorOrder.objects.filter(vendor=vendor).count()
    pending_shipments = VendorOrder.objects.filter(
        vendor=vendor, status='CONFIRMED'
    ).count()

    return Response({
        'total_sales': str(sales['total'] or 0),
        'total_commission': str(sales['commission'] or 0),
        'net_payable': str(sales['net'] or 0),
        'orders_count': orders_count,
        'pending_shipments': pending_shipments,
    })


@api_view(['GET'])
@permission_classes([IsAdmin])
def admin_dashboard_view(request):
    from django.db.models import Count, Sum
    from datetime import timedelta

    today = timezone.now().date()
    start = today - timedelta(days=30)

    total_orders = CustomerOrder.objects.count()
    total_gmv = CustomerOrder.objects.filter(
        status__in=['PAID', 'CONFIRMED', 'PROCESSING', 'SHIPPED', 'DELIVERED', 'COMPLETED']
    ).aggregate(total=Sum('grand_total'))['total'] or 0

    customers_count = User.objects.filter(role=User.Role.CUSTOMER).count()
    vendors_count = Vendor.objects.count()

    recent_orders = (
        CustomerOrder.objects.order_by('-placed_at')[:5]
        .values('order_number', 'status', 'grand_total', 'placed_at')
    )

    return Response({
        'total_orders': total_orders,
        'total_gmv': str(total_gmv),
        'customers_count': customers_count,
        'vendors_count': vendors_count,
        'recent_orders': list(recent_orders),
    })


@api_view(['GET'])
@permission_classes([IsAdmin])
def admin_audit_logs(request):
    from api.audit.models import AuditLog
    logs = AuditLog.objects.order_by('-created_at')[:50].values(
        'id', 'action', 'entity', 'entity_id', 'actor__email', 'created_at'
    )
    return Response({'logs': list(logs)})
