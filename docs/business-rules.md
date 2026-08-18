# AabhaStore — Confirmed Business Rules & Decisions

> **Status:** Confirmed by product owner
> **Date:** 2026-08-15
> **Applies to:** All implementation phases

---

## 1. Tax Model

**Decision:** Configurable per-SKU and per-order tax.

- Each SKU can have its own tax rate (e.g., GST slab by HSN code).
- Orders can also have order-level taxes (e.g., shipping tax, service tax).
- Tax can be **inclusive** or **exclusive** of the displayed price — configurable per vendor.
- Tax remittance responsibility is configurable per vendor (platform handles vs. vendor self-assesses).

**Implementation notes:**
- `SKU.tax_percent` (per-SKU tax rate)
- `SKU.tax_inclusive` (bool — is tax included in selling price?)
- `OrderItem.tax_amount`, `OrderItem.tax_percent` (snapshots)
- `CustomerOrder.tax_total` (sum of all item + order-level taxes)
- `Vendor.tax_remittance` (PLATFORM / VENDOR)

---

## 2. Shipping Cost

**Decision:** Multiple configurable shipping strategies; return shipping cost is configurable.

Supported strategies (configurable per vendor, with platform defaults):
1. **Flat rate per order** — single fee for the entire order
2. **Flat rate per vendor** — each vendor's items incur a separate shipping fee
3. **Per-item shipping** — each item has its own shipping cost
4. **Weight-based** — cost based on total order weight and slabs
5. **Free shipping** — above a configurable order value

**Return shipping cost** — who bears it (configurable per vendor):
- Customer
- Vendor
- Platform

**Implementation notes:**
- `Vendor.shipping_strategy` (FLAT_ORDER / FLAT_VENDOR / PER_ITEM / WEIGHT / FREE)
- `Vendor.free_shipping_threshold` (nullable)
- `Vendor.return_shipping_bearer` (CUSTOMER / VENDOR / PLATFORM)
- `ShippingRate` model for weight slabs
- `OrderItem.shipping_amount` (snapshot)

---

## 3. Commission Calculation

**Decision:** Commission is configurable per vendor and per product/category.

- Default commission % on the vendor profile.
- Per-category override via `VendorCommissionRule`.
- Per-product override via `SKU.commission_percent` (highest priority).
- Commission is calculated on the **product selling price (pre-tax)** by default, configurable to include tax.

**Priority:** `SKU.commission_percent` > `VendorCommissionRule(category)` > `Vendor.commission_percent`

**Implementation notes:**
- `SKU.commission_percent` (nullable — falls back to vendor/category rule)
- `VendorCommissionRule` already supports per-category overrides
- Commission snapshots stored on `VendorOrder.commission_amount` at order time

---

## 4. Cancellation Window

**Decision:** Platform sets a default cancellation window; vendors can override.

- **Platform default:** 24 hours from order placement, or until the order is shipped (whichever comes first).
- Vendors can configure their own window (e.g., 12 hours, 48 hours, until-shipped).
- No cancellation fee for cancellations within the window.
- After the window, cancellation requires vendor approval (or is disallowed).

**Implementation notes:**
- `Vendor.cancellation_window_hours` (nullable — falls back to platform default)
- `PlatformConfig.cancellation_window_hours` (default: 24)
- `CancellationRequest` flow for post-window cancellations

---

## 5. Return Window

**Decision:** Platform sets a default return window; vendors can override.

- **Platform default:** 7 days from delivery.
- Vendors can configure their own window (e.g., 3, 7, 15, 30 days).
- Non-returnable categories can be configured (e.g., perishables, personal care, digital goods).

**Implementation notes:**
- `Vendor.return_window_days` (nullable — falls back to platform default)
- `PlatformConfig.return_window_days` (default: 7)
- `Category.is_returnable` (bool, default True)
- `SKU.is_returnable` (bool, default True — overrides category)

---

## 6. Refund Timing

**Decision:** Refund timing depends on the vendor; escalations handled via ticketing.

- **Standard flow:** Refund is initiated after the returned item is received and inspected.
- **Vendor-configurable:** Some vendors may choose to issue refunds immediately upon return approval (before inspection).
- **Escalation:** If a refund is delayed or disputed, either party can raise a support ticket. Platform admins can force-approve/process refunds.

**Implementation notes:**
- `Vendor.refund_policy` (AFTER_INSPECTION / ON_APPROVAL)
- New `support` app for ticketing (see section 16)
- Admin can manually trigger refunds

---

## 7. Settlement Period

**Decision:** Follow e-commerce industry standards; configurable.

- **Default:** Bi-weekly settlements (1st and 15th of each month).
- Configurable per vendor: weekly, bi-weekly, monthly.
- **Minimum payout threshold:** ₹100 (configurable).
- Payouts are batched and processed via Celery.

**Implementation notes:**
- `Vendor.settlement_period` (WEEKLY / BIWEEKLY / MONTHLY)
- `Vendor.min_payout_threshold` (default: 100.00)
- `PlatformConfig.default_settlement_period` (default: BIWEEKLY)

---

## 8. Payment Gateway

**Decision:** Support multiple free/zero-MDR gateways + manual/cash payment option.

**Primary gateways (India-focused, zero/low MDR):**
- **Razorpay** (UPI, cards, net banking, wallets, EMI)
- **Cashfree** (UPI, cards, net banking, wallets)
- **PayU** (UPI, cards, net banking, wallets)

**Manual payment options:**
- **Cash on Delivery (COD)** — configurable per vendor/SKU
- **Bank transfer / UPI manual** — customer uploads payment proof; admin/vendor verifies

**Implementation notes:**
- `PaymentGateway` model (name, is_active, config)
- `Payment.gateway` (RAZORPAY / CASHFREE / PAYU / COD / MANUAL)
- `Payment.payment_proof` (file, for manual payments)
- `Payment.verified_by` (admin/vendor, for manual verification)
- Webhook handlers per gateway

---

## 9. Vendor KYC

**Decision:** Standard KYC flow with document verification.

**Required documents (India):**
- **Individual:** PAN card, Aadhaar (masked), bank account proof, address proof
- **Business:** GSTIN, PAN, business registration (CIN/LLPIN), cancelled cheque, address proof

**Verification flow:**
1. Vendor registers and submits documents
2. Admin reviews documents (manual review)
3. On approval, vendor status → ACTIVE
4. Documents are stored encrypted in S3 (private bucket)

**Implementation notes:**
- `VendorDocument.document_type` (PAN / AADHAAR / GSTIN / CIN / BANK_PROOF / ADDRESS_PROOF / OTHER)
- `VendorDocument.status` (PENDING / APPROVED / REJECTED)
- `VendorDocument.rejection_reason`
- `Vendor.status` (PENDING / ACTIVE / SUSPENDED / CLOSED)

---

## 10. Product Approval

**Decision:** Auto-publish after KYC; admin can flag/remove listings.

- If a vendor's KYC is complete and status is ACTIVE, they can list products **independently without admin approval**.
- Admin can **flag** a listing (e.g., for policy violation, incorrect category, counterfeit).
- Flagged listings are **hidden from the storefront** and the vendor is notified.
- Vendor can edit and resubmit; admin reviews and unflags.

**Implementation notes:**
- `VendorListing.status` (DRAFT / ACTIVE / FLAGGED / REMOVED)
- `VendorListing.flagged_by`, `flagged_at`, `flag_reason`
- `VendorListing.unflagged_by`, `unflagged_at`
- Notification sent to vendor on flag/unflag

---

## 11. Guest Cart

**Decision:** Guest carts persist and migrate on login.

- Guest cart is stored server-side, keyed by a session/cookie token (not just localStorage).
- Cart persists for **30 days** of inactivity.
- On login, guest cart is **merged** with the user's existing cart:
  - Same SKU → quantities are added (capped at stock level)
  - Different SKUs → union of both carts
- Cart is re-validated at checkout (prices, stock, availability).

**Implementation notes:**
- `Cart.session_key` (nullable, for guests)
- `Cart.user` (nullable, for logged-in users)
- `Cart.updated_at` — used for 30-day expiry cleanup (Celery task)
- `POST /api/v1/cart/migrate/` — merge on login

---

## 12. Review Eligibility

**Decision:** Only verified purchasers can review.

- A customer can only review a product they have **purchased and received** (order status = DELIVERED or COMPLETED).
- "Verified purchase" = the customer has a delivered order containing that SKU.
- One review per product per customer (unique constraint).
- Reviews are moderated (PENDING → APPROVED/REJECTED/HIDDEN).

**Implementation notes:**
- `Review.is_verified_purchase` (bool, always True for customer reviews)
- `Review.vendor_order_item` (FK → OrderItem, links to the delivered item)
- Validation: only allow review if `OrderItem.status = DELIVERED` and belongs to the requesting customer

---

## 13. Currency

**Decision:** Multi-currency with live exchange rates.

- **Base currency:** INR (₹)
- **Display currencies:** Configurable (USD, EUR, GBP, AED, etc.)
- Exchange rates fetched from a live API (e.g., exchangerate-api, Open Exchange Rates) via Celery (daily sync).
- Prices are stored in INR; display conversion happens at the API layer.
- Orders are always placed in INR (converted at checkout time).

**Implementation notes:**
- `Currency` model (code, symbol, is_base, exchange_rate, updated_at)
- `PlatformConfig.base_currency` (default: INR)
- Celery task: `sync_exchange_rates` (daily)
- API layer converts prices for display based on `Accept-Language` or `?currency=` param

---

## 14. Order / Invoice Number Format

**Decision:** Vendor-customizable prefixes/suffixes for their orders and invoices.

- **Platform default:** `ORD-{YYYY}-{6-digit-seq}` and `INV-{YYYY}-{6-digit-seq}`
- Vendors can configure their own prefix/suffix for **vendor-facing** order numbers and invoices (e.g., `VNDR-ORD-2026-0001`).
- Customer-facing order numbers always use the platform format.

**Implementation notes:**
- `Vendor.order_prefix`, `Vendor.order_suffix` (nullable)
- `Vendor.invoice_prefix`, `Vendor.invoice_suffix` (nullable)
- `CustomerOrder.order_number` (platform format)
- `VendorOrder.vendor_order_number` (vendor-customized format)
- `VendorInvoice.invoice_number` (vendor-customized format)

---

## 15. Admin Staff Roles

**Decision:** Granular sub-roles with separate dashboards.

**Admin sub-roles:**
- **Super Admin** — full access
- **Finance Admin** — settlements, payouts, refunds, invoices, ledger
- **Catalog Admin** — products, categories, brands, vendor listings
- **Support Admin** — tickets, returns, escalations, customer disputes
- **Vendor Admin** — vendor onboarding, KYC, suspensions
- **Analytics Admin** — dashboards, reports, exports

**Dashboards:**
- **Customer dashboard** — orders, returns, refunds, wishlist, addresses, reviews
- **Vendor dashboard** — sales, orders, inventory, returns, revenue, commission, settlements, payouts
- **Admin dashboard** — GMV, revenue, orders, customers, vendors, inventory, returns, refunds, commission, profit, pending payouts
- **Staff dashboard** — role-specific views (finance, catalog, support, vendor)

**Login security:**
- Staff/admin use a **separate login URL** (`/admin/login/` or `/staff/login/`) with stricter rate limiting and optional 2FA.
- Landing page for customers is the storefront (product browsing).
- Staff/admin are redirected to their role-specific dashboard after login.

**Implementation notes:**
- `User.role` (CUSTOMER / VENDOR / ADMIN / STAFF)
- `User.staff_role` (SUPER_ADMIN / FINANCE / CATALOG / SUPPORT / VENDOR_ADMIN / ANALYTICS)
- Separate login endpoints: `/api/v1/auth/login/` (customer) and `/api/v1/auth/staff-login/` (staff/admin)
- Role-based dashboard endpoints: `/api/v1/customer/dashboard/`, `/api/v1/vendor/dashboard/`, `/api/v1/admin/dashboard/`, `/api/v1/staff/dashboard/`

---

## 16. Support / Ticketing System (New)

**Decision:** Add a support ticketing system for escalations and disputes.

**Use cases:**
- Refund disputes (customer vs. vendor)
- Return issues
- Payment failures
- Order issues
- Vendor KYC issues
- General support

**Entities:**
- `Ticket` — id, subject, description, priority, status, requester, assignee, related entity (order/refund/return)
- `TicketMessage` — conversation thread (user/admin/vendor)
- `TicketAttachment` — files (S3)
- `TicketStatusHistory` — status audit

**Ticket states:**
```
OPEN → IN_PROGRESS → RESOLVED
  │          │
  └──► CLOSED  └──► ESCALATED → IN_PROGRESS
```

**Implementation notes:**
- New `support` app
- `Ticket.priority` (LOW / MEDIUM / HIGH / URGENT)
- `Ticket.related_type`, `related_id` (polymorphic: order, refund, return, vendor)
- Notifications on ticket updates
- Admin can assign tickets to staff

---

## 17. Price Lists & Discounts (New)

**Decision:** Support price lists, bulk pricing, and scheduled discounts.

**Price List:**
- Vendors can create named price lists (e.g., "Wholesale", "Festive Sale", "Clearance").
- Each price list has effective dates and applies to specific SKUs.
- A SKU can have multiple price lists; the active one (by date) takes precedence.

**Discounts:**
- **Scheduled discounts** — e.g., festive sales (Diwali, New Year), flash sales.
- **Bulk pricing** — quantity-based tiers (e.g., 2+ items = 5% off, 5+ = 10% off).
- **Coupon codes** — already in the promotions domain.

**Entities:**
- `PriceList` — name, vendor, starts_at, ends_at, is_active
- `PriceListItem` — price_list, sku, price, min_quantity (nullable)
- `ScheduledDiscount` — name, discount_type (PERCENTAGE/FIXED), value, scope (SKU/CATEGORY/VENDOR/ORDER), starts_at, ends_at, is_active

**Priority at checkout:**
1. Coupon code (highest)
2. Scheduled discount
3. Price list
4. Regular SKU selling price

**Implementation notes:**
- `PriceList` and `PriceListItem` in the `catalog` app
- `ScheduledDiscount` in the `promotions` app
- Checkout service evaluates all applicable discounts in priority order

---

## 18. Festive Sales & Campaigns (New)

**Decision:** Support festive sales and marketing campaigns.

**Campaign types:**
- **Festive sales** — Diwali, New Year, Independence Day, etc.
- **Flash sales** — time-limited (e.g., 2-hour window)
- **Category sales** — e.g., "Electronics Week"
- **Vendor-specific sales** — vendor-initiated promotions

**Entities:**
- `Campaign` — name, type (FESTIVE/FLASH/CATEGORY/VENDOR), starts_at, ends_at, is_active
- `CampaignDiscount` — campaign, discount_type, discount_value, scope (SKU/CATEGORY/VENDOR/ORDER), min_order_value, max_discount
- `CampaignBanner` — image (S3), link, sort_order

**Implementation notes:**
- `Campaign` and `CampaignDiscount` in the `promotions` app
- `CampaignBanner` in the `catalog` app (storefront display)
- Campaigns are evaluated at checkout alongside price lists and coupons

---

## 19. Multi-Currency Display (New)

**Decision:** Multi-currency display with live rates (see section 13).

**Storefront behavior:**
- Customer can select display currency (default: INR).
- All product prices, cart totals, and order summaries are shown in the selected currency.
- Checkout always converts to INR for the actual charge.
- Exchange rates are cached and synced daily.

**Implementation notes:**
- `Currency` model with `exchange_rate` (relative to base INR)
- API middleware/helper converts prices for display
- `?currency=USD` query param or `Accept-Language` header
- Celery task syncs rates daily from a free API

---

## 20. Vendor-Customizable Invoices (New)

**Decision:** Vendors can customize their invoice branding and numbering.

**Customization options:**
- **Logo** — upload vendor logo for invoice header
- **Prefix/Suffix** — custom invoice number format
- **Footer text** — terms, bank details, GSTIN
- **Color scheme** — optional branding

**Implementation notes:**
- `Vendor.invoice_logo` (S3 key)
- `Vendor.invoice_prefix`, `Vendor.invoice_suffix`
- `Vendor.invoice_footer_text`
- `Vendor.invoice_theme` (JSON — colors, fonts)
- PDF generation uses vendor branding

---

## 21. Role-Based Dashboards (New)

**Decision:** Each role has its own dashboard with role-specific data.

**Customer dashboard:**
- Orders, returns, refunds, wishlist, addresses, reviews, notification preferences

**Vendor dashboard:**
- Sales overview, orders, inventory, returns, revenue, commission, pending settlements, payouts, product performance

**Admin dashboard:**
- GMV, revenue, orders, customers, vendors, inventory, returns, refunds, commission, profit, pending payouts, platform health

**Staff dashboards (role-specific):**
- **Finance:** settlements, payouts, refunds, invoices, ledger
- **Catalog:** products, categories, listings, flags
- **Support:** tickets, returns, escalations
- **Vendor Admin:** vendor onboarding, KYC, suspensions

**Implementation notes:**
- Materialized aggregate tables (`DailySalesAggregate`, `VendorDailySalesAggregate`)
- Celery tasks update aggregates periodically
- Dashboard APIs read from aggregates, not raw transactional tables

---

## 22. Secure Staff/Admin Login (New)

**Decision:** Separate, more secure login flow for staff/admin.

**Security measures:**
- Separate login URL (`/staff/login/` or `/api/v1/auth/staff-login/`)
- Stricter rate limiting (3 attempts / 15 min)
- Mandatory 2FA for staff/admin accounts
- Session-based auth (not JWT) for staff/admin — server-side sessions with rotation
- IP allowlisting (optional, configurable)
- Audit logging of all staff/admin logins

**Implementation notes:**
- `User.staff_role` field
- Separate `StaffLoginView` with stricter throttling
- `django-otp` mandatory for staff/admin
- Session auth for staff/admin; JWT for customer/vendor APIs
- `AuditLog` records all staff login attempts (success/failure, IP, user agent)

---

## 23. Storefront Landing Page (New)

**Decision:** Customer-facing landing page is a standard e-commerce storefront.

**Features:**
- Product grid with images, prices, ratings
- Category navigation
- Search with filters (price, brand, category, rating, vendor)
- Sort options (relevance, price low-high, price high-low, newest, rating)
- Featured products / campaigns banners
- Vendor storefronts (browse products by vendor)

**Implementation notes:**
- Public APIs: `GET /api/v1/products/`, `GET /api/v1/categories/`, `GET /api/v1/search/`
- Campaign banners on the landing page
- No authentication required for browsing

---

## Summary of New/Updated Domains

| Domain | Changes |
|--------|---------|
| `catalog` | + `PriceList`, `PriceListItem`, `CampaignBanner` |
| `promotions` | + `ScheduledDiscount`, `Campaign`, `CampaignDiscount` |
| `support` | **New app** — `Ticket`, `TicketMessage`, `TicketAttachment`, `TicketStatusHistory` |
| `accounts` | + `User.staff_role`, separate staff login, mandatory 2FA for staff |
| `vendors` | + `Vendor.shipping_strategy`, `Vendor.return_shipping_bearer`, `Vendor.refund_policy`, `Vendor.settlement_period`, `Vendor.min_payout_threshold`, `Vendor.cancellation_window_hours`, `Vendor.return_window_days`, `Vendor.tax_remittance`, `Vendor.invoice_logo/prefix/suffix/footer/theme`, `Vendor.order_prefix/suffix` |
| `payments` | + `PaymentGateway` model, COD, manual payment with proof |
| `finance` | + `Currency` model, exchange rate sync |
| `reporting` | + Role-specific dashboards, materialized aggregates |