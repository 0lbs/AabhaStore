from rest_framework.permissions import BasePermission


class IsCustomer(BasePermission):
    """Allow only customers."""
    message = 'Customer access required.'

    def has_permission(self, request, view):
        return bool(
            request.user
            and request.user.is_authenticated
            and request.user.is_customer
        )


class IsVendorUser(BasePermission):
    """Allow authenticated vendor users."""
    message = 'Vendor access required.'

    def has_permission(self, request, view):
        return bool(
            request.user
            and request.user.is_authenticated
            and request.user.is_vendor
            and request.user.vendor_memberships.filter(is_active=True).exists()
        )

    def has_object_permission(self, request, view, obj):
        if not request.user.is_authenticated:
            return False
        # All vendor users can access their own vendor's objects
        vendor = getattr(obj, 'vendor', None)
        if vendor is None and hasattr(obj, 'vendor_order'):
            vendor = obj.vendor_order.vendor
        if vendor is None and hasattr(obj, 'listing'):
            vendor = obj.listing.vendor
        if vendor is None:
            return False
        return request.user.vendor_memberships.filter(
            vendor=vendor, is_active=True
        ).exists()


class IsVendorOwner(BasePermission):
    """Only vendor owners."""
    message = 'Vendor owner access required.'

    def has_permission(self, request, view):
        if not request.user.is_authenticated or not request.user.is_vendor:
            return False
        return request.user.vendor_memberships.filter(
            role='OWNER', is_active=True
        ).exists()


class IsVendorManager(BasePermission):
    """Owner or Manager."""
    message = 'Vendor manager access required.'

    def has_permission(self, request, view):
        if not request.user.is_authenticated or not request.user.is_vendor:
            return False
        return request.user.vendor_memberships.filter(
            role__in=['OWNER', 'MANAGER'], is_active=True
        ).exists()


class IsVendorInventory(BasePermission):
    """Owner, Manager, or Inventory."""
    message = 'Vendor inventory access required.'

    def has_permission(self, request, view):
        if not request.user.is_authenticated or not request.user.is_vendor:
            return False
        return request.user.vendor_memberships.filter(
            role__in=['OWNER', 'MANAGER', 'INVENTORY'], is_active=True
        ).exists()


class IsVendorFinance(BasePermission):
    """Owner, Manager, or Finance."""
    message = 'Vendor finance access required.'

    def has_permission(self, request, view):
        if not request.user.is_authenticated or not request.user.is_vendor:
            return False
        return request.user.vendor_memberships.filter(
            role__in=['OWNER', 'MANAGER', 'FINANCE'], is_active=True
        ).exists()


class IsAdmin(BasePermission):
    """Admin or staff."""
    message = 'Admin access required.'

    def has_permission(self, request, view):
        return bool(
            request.user
            and request.user.is_authenticated
            and request.user.is_admin
        )


class IsSuperAdmin(BasePermission):
    """Super admin only."""
    message = 'Super admin access required.'

    def has_permission(self, request, view):
        return bool(
            request.user
            and request.user.is_authenticated
            and (request.user.is_superuser or request.user.staff_role == 'SUPER_ADMIN')
        )


class IsFinanceAdmin(BasePermission):
    """Finance staff."""
    message = 'Finance admin access required.'

    def has_permission(self, request, view):
        return bool(
            request.user
            and request.user.is_authenticated
            and request.user.is_admin
            and (request.user.is_superuser or request.user.staff_role in ('SUPER_ADMIN', 'FINANCE'))
        )