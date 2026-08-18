# AabhaStore Marketplace — Backend Architecture

## 1. Architecture Overview

### 1.1 System Context

```
┌─────────────────┐
│   React SPA     │
│  (frontend/)    │
└────────┬────────┘
         │ HTTPS / JSON REST
         ▼
┌─────────────────────────────────────┐
│   Django REST Framework API         │
│   /api/v1/                          │
│                                     │
│  ┌─────────┐ ┌─────────┐ ┌────────┐ │
│  │ accounts│ │ catalog │ │ vendors│ │
│  ├─────────┤ ├─────────┤ ├────────┤ │
│  │ inventory│ │ cart   │ │ orders │ │
│  ├─────────┤ ├─────────┤ ├────────┤ │
│  │ payments│ │ returns │ │ finance│ │
│  ├─────────┤ ├─────────┤ ├────────┤ │
│  │ invoices│ │ shipping│ │ reviews│ │
│  ├─────────┤ ├─────────┤ ├────────┤ │
│  │promotions││notific. │ │ audit  │ │
│  └─────────┘ └─────────┘ └────────┘ │
└──────┬──────────────┬───────────────┘
       │              │
       ▼              ▼
┌─────────────┐  ┌──────────────┐
│ PostgreSQL  │  │ Redis        │
│ (primary DB)│  │ (cache/broker)│
└─────────────┘  └──────┬───────┘
                        │
                        ▼
                 ┌──────────────┐
                 │ Celery       │
                 │ (async tasks)│
                 └──────────────┘
                        │
                        ▼
              ┌─────────────────────┐
              │ S3-compatible storage│
              │ (images, invoices,  │
              │  documents)         │
              └─────────────────────┘
```

### 1.2 Design Principles

1. **Backend is the source of truth** — all pricing, totals, permissions, inventory, and payment decisions are computed server-side. The React frontend only renders data.
2. **Domain-driven modules** — each Django app owns its business logic and data; cross-domain access happens through service functions, not direct model manipulation.
3. **Immutable financial records** — financial transactions are append-only. Corrections are new entries, never edits.
4. **Ledger-based inventory** — stock is tracked as a ledger of transactions; current quantity is derived/validated against the ledger.
5. **Explicit state machines** — every stateful entity has defined states and valid transitions, enforced in code and DB constraints.
6. **Multi-vendor from day one** — orders, shipments, settlements, and returns all support per-vendor granularity.
7. **Partial operations natively** — partial cancellation, partial return, partial refund are first-class.
8. **Historical snapshots** — order items, invoices, and settlements store the values that were true at the time, not live references.

### 1.3 Domain Boundaries

| App | Owns | Notes |
|-----|------|-------|
| `accounts` | Users, authentication, profiles, addresses | Custom `User` model; address book |
| `catalog` | Categories, brands, products, attributes, variants, images | Global catalog shared by all vendors |
| `vendors` | Vendor profiles, vendor users/roles, documents, bank accounts, commission rules | |
| `inventory` | Warehouses, stock levels, inventory ledger, reservations | Independent of catalog; keyed by SKU |
| `cart` | Guest/customer carts, cart items | Transient; no business-critical pricing |
| `orders` | Customer orders, vendor orders, order items, status history, cancellations | |
| `payments` | Payment intents, transactions, gateway integration, webhooks, refunds | |
| `returns` | Return requests, return items, inspection | |
| `finance` | Double-entry ledger, settlements, payouts | |
| `invoices` | Customer/vendor invoices, PDF generation | Snapshot-based |
| `shipping` | Shipments, couriers, tracking events | |
| `reviews` | Product reviews, ratings, moderation | |
| `promotions` | Coupons, discount rules, campaigns, scheduled discounts | Applied at checkout via a rule engine |
| `support` | Support tickets, escalations, disputes | New — added per business rules |
| `notifications` | Templates, events, channels (email/SMS/push/in-app) | Consumed via Celery |
| `audit` | Audit log for sensitive actions | Append-only |
| `reporting` | Dashboard read-models, materialized aggregates | No business logic; reads only |

**Merges / splits rationale:**

- **`dashboard` → `reporting`**: Dashboards are read models. Keeping them in a separate app that only reads from materialized aggregates prevents expensive queries against transactional tables and keeps business logic out of reporting.
- **`invoices` separate from `finance`**: Invoices have their own lifecycle (numbering, PDF, snapshots) and are consumed by both customers and vendors. Finance handles money movement; invoices document it.
- **`cart` separate from `orders`**: Cart is transient and session-scoped; orders are persistent and financial. Merging them would couple transient state with financial records.
- **`refunds` merged into `payments`**: Refunds are payment operations (money back through the gateway). They reference payments directly. Keeping them together avoids circular dependencies between `payments` and a separate `refunds` app.
- **`shipping` separate from `orders`**: A shipment can span multiple order items and has its own lifecycle (courier, tracking). Orders reference shipments, not the other way around.
- **`support` added as a new app**: Handles escalations, disputes, and customer/vendor support tickets. It references orders, refunds, and returns polymorphically but owns its own lifecycle.
- **`price lists` in `catalog`**: Price lists are catalog-level pricing structures (wholesale, festive, clearance) that apply to SKUs. They belong with the catalog since they define how products are priced.
- **`campaigns` in `promotions`**: Festive sales, flash sales, and category campaigns are promotional constructs. They belong with coupons and scheduled discounts in the promotions domain.

---

## 2. Complete Domain / Entity List

### 2.1 accounts
| Entity | Purpose |
|--------|---------|
| `User` | Custom user (email as username), roles: customer/vendor/admin/staff |
| `Address` | Customer address book; snapshots used in orders/invoices |
| `EmailVerificationToken` | Email verification flow |
| `PasswordResetToken` | Password reset flow |
| `OTPDevice` | Optional 2FA (TOTP) |
| `LoginAttempt` | Failed-login tracking for rate limiting / lockout |

### 2.2 catalog
| Entity | Purpose |
|--------|---------|
| `Category` | Self-referencing tree (parent/child) |
| `Brand` | Product brand |
| `Product` | Global catalog item (e.g., "Nike Air Max") |
| `ProductAttribute` | Attribute definition (Color, Size) |
| `ProductAttributeValue` | Attribute value (Black, Size 8) |
| `ProductVariant` | Combination of attribute values (Black/Size 8) |
| `ProductImage` | Product/variant images (S3 keys) |

### 2.3 vendors
| Entity | Purpose |
|--------|---------|
| `Vendor` | Vendor profile, status (PENDING/ACTIVE/SUSPENDED/CLOSED) |
| `VendorUser` | M2M: vendor ↔ user with role (OWNER/MANAGER/INVENTORY/FINANCE/SUPPORT) |
| `VendorAddress` | Vendor registered/warehouse addresses |
| `VendorDocument` | KYC/business documents (S3 keys) |
| `VendorBankAccount` | Payout bank details |
| `VendorCommissionRule` | Commission % per vendor (optionally per category) |
| `VendorStatusHistory` | Status change audit |

### 2.4 catalog — vendor listings
| Entity | Purpose |
|--------|---------|
| `VendorListing` | Vendor's offering of a `Product`; vendor-specific price, status |
| `SKU` | Purchasable unit = VendorListing + ProductVariant; unique per vendor; has price, MRP, status |

### 2.5 inventory
| Entity | Purpose |
|--------|---------|
| `Warehouse` | Physical storage location (owned by vendor or platform) |
| `StockLevel` | Current available/reserved/damaged quantity per SKU per warehouse |
| `InventoryTransaction` | Append-only ledger: STOCK_IN, SALE, RESERVATION, RESERVATION_RELEASE, RETURN, DAMAGE, ADJUSTMENT, TRANSFER |
| `StockReservation` | Active reservation tied to checkout/order |

### 2.6 cart
| Entity | Purpose |
|--------|---------|
| `Cart` | Session or user-scoped cart |
| `CartItem` | SKU + quantity |

### 2.7 orders
| Entity | Purpose |
|--------|---------|
| `CustomerOrder` | Customer-level order; totals, status |
| `VendorOrder` | Per-vendor sub-order; vendor totals, commission, status |
| `OrderItem` | SKU + quantity + unit price snapshot + tax snapshot + status |
| `OrderStatusHistory` | Status transition audit (actor, from, to, reason, timestamp) |
| `CancellationRequest` | Full/partial cancellation request |
| `CancellationItem` | Item-level cancellation detail |

### 2.8 payments
| Entity | Purpose |
|--------|---------|
| `Payment` | Payment intent for a CustomerOrder; amount, status, gateway ref |
| `PaymentTransaction` | Gateway transaction attempts (authorize/capture) |
| `PaymentGatewayLog` | Raw gateway request/response for debugging |
| `Refund` | Refund record linked to Payment |
| `RefundItem` | Item-level refund allocation |

### 2.9 returns
| Entity | Purpose |
|--------|---------|
| `ReturnRequest` | Customer return request for a VendorOrder/items |
| `ReturnItem` | Item-level return detail |
| `ReturnReason` | Configurable reason catalog |
| `ReturnStatusHistory` | Status transition audit |
| `ReturnInspection` | Inspection result (approved/rejected, condition notes) |

### 2.10 shipping
| Entity | Purpose |
|--------|---------|
| `Shipment` | Per-VendorOrder shipment; courier, tracking number, status |
| `ShipmentItem` | OrderItems in this shipment |
| `Courier` | Courier partner config |
| `TrackingEvent` | Tracking timeline (picked up, in transit, delivered, failed) |

### 2.11 finance
| Entity | Purpose |
|--------|---------|
| `JournalEntry` | Double-entry header (date, reference, memo) |
| `JournalEntryLine` | Debit/credit lines (account, amount) |
| `Settlement` | Per-vendor periodic settlement; snapshot of gross, commission, fees, net |
| `SettlementItem` | Order-level breakdown of a settlement |
| `Payout` | Actual money transfer to vendor bank |
| `PayoutItem` | Settlement(s) included in a payout |

### 2.12 invoices
| Entity | Purpose |
|--------|---------|
| `CustomerInvoice` | Invoice for a CustomerOrder; snapshot of billing/shipping addresses, totals |
| `CustomerInvoiceItem` | Line items with price/tax snapshots |
| `VendorInvoice` | Invoice for a VendorOrder (for vendor records) |
| `VendorInvoiceItem` | Line items |

### 2.13 reviews
| Entity | Purpose |
|--------|---------|
| `Review` | Product review; rating, title, body, verified purchase flag, status |
| `ReviewImage` | Review images (S3 keys) |

### 2.14 promotions
| Entity | Purpose |
|--------|---------|
| `Promotion` | Discount rule (type, value, scope, dates, limits) |
| `Coupon` | Redeemable code linked to a Promotion |
| `CouponUsage` | Usage record (user, order) for usage limits |
| `ScheduledDiscount` | Time-based discount (festive, flash, category sales) |
| `Campaign` | Marketing campaign (FESTIVE/FLASH/CATEGORY/VENDOR) |
| `CampaignDiscount` | Discount rule within a campaign |

### 2.15 support
| Entity | Purpose |
|--------|---------|
| `Ticket` | Support ticket (subject, priority, status, requester, assignee) |
| `TicketMessage` | Conversation thread (user/admin/vendor) |
| `TicketAttachment` | Files (S3 keys) |
| `TicketStatusHistory` | Status transition audit |

### 2.16 notifications
| Entity | Purpose |
|--------|---------|
| `NotificationTemplate` | Template per event per channel |
| `Notification` | Outbound notification record (channel, recipient, status) |
| `NotificationPreference` | User opt-in/opt-out per event/channel |

### 2.17 audit
| Entity | Purpose |
|--------|---------|
| `AuditLog` | actor, action, entity, entity_id, old_value, new_value, IP, timestamp |

### 2.18 reporting
| Entity | Purpose |
|--------|---------|
| `DailySalesAggregate` | Platform-level daily GMV, orders, revenue |
| `VendorDailySalesAggregate` | Per-vendor daily sales, commission, payables |
| (additional aggregates as needed) | |

### 2.19 catalog — price lists
| Entity | Purpose |
|--------|---------|
| `PriceList` | Named price list (Wholesale, Festive Sale, Clearance) |
| `PriceListItem` | SKU + price within a price list |
| `CampaignBanner` | Storefront banner image for campaigns |

---

## 3. ER / Data Model (Key Entities)

### 3.1 accounts

**User**
- id (PK)
- email (unique, indexed)
- password_hash
- first_name, last_name
- phone (optional, unique)
- is_active, is_staff, is_superuser
- role (CUSTOMER / VENDOR / ADMIN / STAFF)
- email_verified_at
- created_at, updated_at

**Address**
- id (PK)
- user (FK → User)
- label (Home/Work)
- line1, line2, city, state, postal_code, country
- phone
- is_default
- created_at, updated_at

### 3.2 catalog

**Category**
- id (PK)
- parent (FK → Category, null for root)
- name, slug (unique)
- is_active
- sort_order

**Product**
- id (PK)
- category (FK → Category)
- brand (FK → Brand)
- name, slug (unique)
- description
- is_active
- created_at, updated_at

**ProductAttribute**
- id (PK)
- name (Color, Size)
- is_active

**ProductAttributeValue**
- id (PK)
- attribute (FK → ProductAttribute)
- value (Black, Size 8)
- unique(attribute, value)

**ProductVariant**
- id (PK)
- product (FK → Product)
- sku_code (global display code, not purchasable)
- attribute_values (M2M → ProductAttributeValue)
- is_active
- unique(product, attribute_values) — enforced via a join table

**ProductImage**
- id (PK)
- product (FK → Product)
- variant (FK → ProductVariant, nullable)
- image_key (S3 key)
- sort_order

### 3.3 vendors

**Vendor**
- id (PK)
- name, slug (unique)
- description
- logo_key (S3)
- status (PENDING / ACTIVE / SUSPENDED / CLOSED)
- commission_percent (default)
- created_at, updated_at

**VendorUser**
- id (PK)
- vendor (FK → Vendor)
- user (FK → User)
- role (OWNER / MANAGER / INVENTORY / FINANCE / SUPPORT)
- is_active
- unique(vendor, user)

**VendorBankAccount**
- id (PK)
- vendor (FK → Vendor)
- account_holder_name, bank_name, account_number_encrypted, ifsc_code
- is_active
- (encrypted at rest)

**VendorCommissionRule**
- id (PK)
- vendor (FK → Vendor)
- category (FK → Category, nullable = all)
- commission_percent
- effective_from, effective_to (nullable)
- unique(vendor, category, effective_from)

### 3.4 catalog — vendor listings

**VendorListing**
- id (PK)
- vendor (FK → Vendor)
- product (FK → Product)
- status (DRAFT / PENDING_APPROVAL / ACTIVE / INACTIVE / REJECTED)
- is_featured
- unique(vendor, product)

**SKU**
- id (PK)
- listing (FK → VendorListing)
- variant (FK → ProductVariant)
- sku_code (unique per vendor)
- mrp (decimal)
- selling_price (decimal)
- tax_percent (decimal)
- status (ACTIVE / INACTIVE / OUT_OF_STOCK)
- unique(listing, variant)

### 3.5 inventory

**Warehouse**
- id (PK)
- vendor (FK → Vendor, nullable = platform warehouse)
- name, address
- is_active

**StockLevel**
- id (PK)
- sku (FK → SKU)
- warehouse (FK → Warehouse)
- available_qty (int, >= 0)
- reserved_qty (int, >= 0)
- damaged_qty (int, >= 0)
- version (int, for optimistic locking)
- unique(sku, warehouse)

**InventoryTransaction**
- id (PK)
- sku (FK → SKU)
- warehouse (FK → Warehouse)
- transaction_type (STOCK_IN / SALE / RESERVATION / RESERVATION_RELEASE / RETURN / DAMAGE / ADJUSTMENT / TRANSFER)
- quantity (signed int)
- reference_type, reference_id (polymorphic: order, return, adjustment)
- balance_after (int) — snapshot of available qty after this transaction
- created_by (FK → User, nullable)
- created_at
- (append-only; no updates/deletes)

**StockReservation**
- id (PK)
- sku (FK → SKU)
- warehouse (FK → Warehouse)
- order (FK → CustomerOrder, nullable)
- quantity
- status (ACTIVE / CONVERTED / RELEASED / EXPIRED)
- expires_at
- created_at

### 3.6 cart

**Cart**
- id (PK)
- user (FK → User, nullable)
- session_key (char, nullable)
- created_at, updated_at
- (one of user or session_key is set)

**CartItem**
- id (PK)
- cart (FK → Cart)
- sku (FK → SKU)
- quantity (int > 0)
- added_at
- unique(cart, sku)

### 3.7 orders

**CustomerOrder**
- id (PK)
- order_number (unique, human-readable)
- customer (FK → User)
- status (state machine)
- currency
- items_subtotal, discount_total, tax_total, shipping_total, grand_total (decimal)
- billing_address_snapshot (JSON)
- shipping_address_snapshot (JSON)
- coupon (FK → Coupon, nullable)
- placed_at, updated_at

**VendorOrder**
- id (PK)
- customer_order (FK → CustomerOrder)
- vendor (FK → Vendor)
- status (state machine)
- items_subtotal, discount_total, tax_total, shipping_total, vendor_total (decimal)
- commission_amount, gateway_fee_amount, net_payable (decimal)
- unique(customer_order, vendor)

**OrderItem**
- id (PK)
- vendor_order (FK → VendorOrder)
- sku (FK → SKU)
- product_name_snapshot, variant_label_snapshot, sku_code_snapshot
- unit_price, mrp, discount_amount, tax_amount, tax_percent (snapshots)
- quantity
- line_total
- status (PENDING / CONFIRMED / SHIPPED / DELIVERED / CANCELLED / RETURN_REQUESTED / RETURNED)
- unique(vendor_order, sku)

**OrderStatusHistory**
- id (PK)
- order (FK → CustomerOrder or VendorOrder — use two FKs or generic FK)
- previous_status, new_status
- changed_by (FK → User)
- reason (text)
- created_at

**CancellationRequest**
- id (PK)
- order (FK → CustomerOrder)
- requested_by (FK → User)
- reason
- status (PENDING / APPROVED / REJECTED)
- created_at

**CancellationItem**
- id (PK)
- cancellation_request (FK → CancellationRequest)
- order_item (FK → OrderItem)
- quantity
- refund_amount

### 3.8 payments

**Payment**
- id (PK)
- order (FK → CustomerOrder)
- amount (decimal)
- status (INITIATED / AUTHORIZED / CAPTURED / FAILED / TIMEOUT / REFUNDED / PARTIALLY_REFUNDED)
- gateway (char)
- gateway_payment_id
- idempotency_key (unique)
- created_at, updated_at

**PaymentTransaction**
- id (PK)
- payment (FK → Payment)
- transaction_type (AUTHORIZE / CAPTURE / REFUND)
- gateway_transaction_id
- amount
- status (SUCCESS / FAILED / PENDING)
- raw_request, raw_response (JSON)
- created_at

**Refund**
- id (PK)
- payment (FK → Payment)
- amount
- reason
- status (INITIATED / PROCESSING / COMPLETED / FAILED)
- gateway_refund_id
- created_at, updated_at

**RefundItem**
- id (PK)
- refund (FK → Refund)
- order_item (FK → OrderItem)
- quantity
- amount

### 3.9 returns

**ReturnRequest**
- id (PK)
- order (FK → CustomerOrder)
- vendor_order (FK → VendorOrder)
- customer (FK → User)
- reason (FK → ReturnReason)
- status (state machine)
- created_at, updated_at

**ReturnItem**
- id (PK)
- return_request (FK → ReturnRequest)
- order_item (FK → OrderItem)
- quantity
- condition (optional)

**ReturnInspection**
- id (PK)
- return_request (FK → ReturnRequest)
- inspected_by (FK → User)
- result (APPROVED / REJECTED / PARTIAL)
- notes
- created_at

### 3.10 shipping

**Shipment**
- id (PK)
- vendor_order (FK → VendorOrder)
- courier (FK → Courier)
- tracking_number
- status (state machine)
- shipped_at, delivered_at
- created_at, updated_at

**ShipmentItem**
- id (PK)
- shipment (FK → Shipment)
- order_item (FK → OrderItem)
- quantity

**TrackingEvent**
- id (PK)
- shipment (FK → Shipment)
- status (PICKED_UP / IN_TRANSIT / OUT_FOR_DELIVERY / DELIVERED / FAILED_DELIVERY / RETURNED)
- location, description
- event_time
- created_at

### 3.11 finance

**JournalEntry**
- id (PK)
- entry_number (unique)
- entry_date
- reference_type, reference_id (polymorphic)
- memo
- created_at
- (append-only)

**JournalEntryLine**
- id (PK)
- journal_entry (FK → JournalEntry)
- account (char: CASH, CUSTOMER_PAYABLE, VENDOR_PAYABLE, COMMISSION_REVENUE, GATEWAY_FEE, SHIPPING_REVENUE, SHIPPING_COST, TAX_PAYABLE, REFUND_PAYABLE, ADJUSTMENT)
- debit (decimal, >= 0)
- credit (decimal, >= 0)
- (each entry must balance: sum(debit) = sum(credit))

**Settlement**
- id (PK)
- vendor (FK → Vendor)
- period_start, period_end
- gross_sales, commission, gateway_fees, shipping_fees, refunds, adjustments, net_payable
- status (PENDING / CALCULATED / APPROVED / PAID / FAILED)
- currency
- created_at, updated_at

**SettlementItem**
- id (PK)
- settlement (FK → Settlement)
- vendor_order (FK → VendorOrder)
- order_total, commission, gateway_fee, net_amount

**Payout**
- id (PK)
- vendor (FK → Vendor)
- bank_account (FK → VendorBankAccount)
- amount
- status (PENDING / PROCESSING / COMPLETED / FAILED)
- gateway_payout_id
- created_at, updated_at

### 3.12 invoices

**CustomerInvoice**
- id (PK)
- invoice_number (unique)
- order (FK → CustomerOrder)
- billing_address_snapshot (JSON)
- shipping_address_snapshot (JSON)
- items_subtotal, discount_total, tax_total, shipping_total, grand_total
- payment_reference
- pdf_key (S3)
- created_at

**CustomerInvoiceItem**
- id (PK)
- invoice (FK → CustomerInvoice)
- product_name_snapshot, sku_code_snapshot
- unit_price, quantity, tax_amount, line_total

**VendorInvoice** / **VendorInvoiceItem** — analogous, per VendorOrder.

### 3.13 reviews

**Review**
- id (PK)
- product (FK → Product)
- customer (FK → User)
- vendor_order_item (FK → OrderItem, nullable — for verified purchase)
- rating (1–5, check constraint)
- title, body
- is_verified_purchase (bool)
- status (PENDING / APPROVED / REJECTED / HIDDEN)
- created_at, updated_at
- unique(product, customer) — one review per product per customer

### 3.14 promotions

**Promotion**
- id (PK)
- name, code_prefix
- discount_type (PERCENTAGE / FIXED)
- discount_value
- scope (PRODUCT / CATEGORY / VENDOR / ORDER)
- min_order_value, max_discount
- starts_at, ends_at
- usage_limit (nullable), per_customer_limit (nullable)
- is_active

**Coupon**
- id (PK)
- promotion (FK → Promotion)
- code (unique)
- is_active

**CouponUsage**
- id (PK)
- coupon (FK → Coupon)
- user (FK → User)
- order (FK → CustomerOrder)
- used_at
- unique(coupon, order)

### 3.15 support

**Ticket**
- id (PK)
- ticket_number (unique)
- subject, description
- priority (LOW / MEDIUM / HIGH / URGENT)
- status (OPEN / IN_PROGRESS / RESOLVED / CLOSED / ESCALATED)
- requester (FK → User)
- assignee (FK → User, nullable)
- related_type, related_id (polymorphic: order, refund, return, vendor)
- created_at, updated_at

**TicketMessage**
- id (PK)
- ticket (FK → Ticket)
- sender (FK → User)
- message (text)
- created_at

**TicketAttachment**
- id (PK)
- ticket (FK → Ticket)
- message (FK → TicketMessage, nullable)
- file_key (S3)
- created_at

**TicketStatusHistory**
- id (PK)
- ticket (FK → Ticket)
- previous_status, new_status
- changed_by (FK → User)
- reason (text)
- created_at

### 3.16 catalog — price lists

**PriceList**
- id (PK)
- vendor (FK → Vendor)
- name (Wholesale, Festive Sale, Clearance)
- starts_at, ends_at
- is_active
- created_at, updated_at

**PriceListItem**
- id (PK)
- price_list (FK → PriceList)
- sku (FK → SKU)
- price (decimal)
- min_quantity (int, nullable — for bulk pricing)
- unique(price_list, sku, min_quantity)

**CampaignBanner**
- id (PK)
- campaign (FK → Campaign, nullable)
- image_key (S3)
- link (URL, nullable)
- sort_order
- is_active

### 3.17 promotions — campaigns

**ScheduledDiscount**
- id (PK)
- name
- discount_type (PERCENTAGE / FIXED)
- discount_value
- scope (SKU / CATEGORY / VENDOR / ORDER)
- starts_at, ends_at
- is_active

**Campaign**
- id (PK)
- name
- type (FESTIVE / FLASH / CATEGORY / VENDOR)
- starts_at, ends_at
- is_active

**CampaignDiscount**
- id (PK)
- campaign (FK → Campaign)
- discount_type (PERCENTAGE / FIXED)
- discount_value
- scope (SKU / CATEGORY / VENDOR / ORDER)
- min_order_value, max_discount

### 3.18 finance — currency

**Currency**
- id (PK)
- code (USD, EUR, GBP, AED)
- symbol ($, €, £, د.إ)
- is_base (bool — INR is base)
- exchange_rate (decimal, relative to base)
- updated_at

### 3.19 payments — gateway

**PaymentGateway**
- id (PK)
- name (RAZORPAY / CASHFREE / PAYU / COD / MANUAL)
- is_active
- config (JSON — API keys, webhook secrets)
- created_at, updated_at

### 3.20 notifications

**NotificationTemplate**
- id (PK)
- event (char)
- channel (EMAIL / SMS / PUSH / IN_APP)
- subject, body (with placeholders)
- is_active

**Notification**
- id (PK)
- user (FK → User)
- event (char)
- channel (char)
- subject, body
- status (QUEUED / SENT / FAILED)
- sent_at
- created_at

**NotificationPreference**
- id (PK)
- user (FK → User)
- event (char)
- channel (char)
- is_enabled (bool)
- unique(user, event, channel)

### 3.21 audit

**AuditLog**
- id (PK)
- actor (FK → User, nullable)
- action (char)
- entity (char)
- entity_id (char)
- old_value (JSON, nullable)
- new_value (JSON, nullable)
- ip_address
- created_at
- (append-only; indexed on (entity, entity_id) and actor)

### 3.22 reporting

**DailySalesAggregate**
- id (PK)
- date (unique)
- gmv, order_count, customer_count, revenue, commission, refunds
- updated_at

**VendorDailySalesAggregate**
- id (PK)
- vendor (FK → Vendor)
- date
- gmv, order_count, commission, net_payable
- unique(vendor, date)

---

## 4. Relationship Diagram

```
accounts.User ──< Address
      │
      ├──< VendorUser >── vendors.Vendor
      │                        │
      │                        ├──< VendorAddress
      │                        ├──< VendorDocument
      │                        ├──< VendorBankAccount
      │                        └──< VendorCommissionRule
      │
      └──< Review (customer)

catalog.Category ──< catalog.Product ──< catalog.ProductVariant
      │                  │                    │
      │                  └──< ProductImage    └──< ProductAttributeValue >── ProductAttribute
      │
      └──< VendorCommissionRule (per-category)

vendors.Vendor ──< VendorListing ──< SKU ──< StockLevel >── inventory.Warehouse
                        │              │
                        │              ├──< InventoryTransaction
                        │              └──< StockReservation
                        │
                        └──< VendorOrder

cart.Cart ──< CartItem >── SKU

orders.CustomerOrder ──< VendorOrder ──< OrderItem >── SKU
      │                     │              │
      │                     ├──< Shipment ──< ShipmentItem
      │                     └──< SettlementItem
      │
      ├──< OrderStatusHistory
      ├──< CancellationRequest ──< CancellationItem
      └──< Payment ──< PaymentTransaction
               │
               └──< Refund ──< RefundItem

returns.ReturnRequest ──< ReturnItem >── OrderItem
      │
      ├──< ReturnStatusHistory
      └──< ReturnInspection

finance.JournalEntry ──< JournalEntryLine
finance.Settlement ──< SettlementItem
finance.Payout ──< PayoutItem

invoices.CustomerInvoice ──< CustomerInvoiceItem
invoices.VendorInvoice ──< VendorInvoiceItem

promotions.Promotion ──< Coupon ──< CouponUsage
promotions.Campaign ──< CampaignDiscount
promotions.ScheduledDiscount

catalog.PriceList ──< PriceListItem >── SKU
catalog.CampaignBanner

support.Ticket ──< TicketMessage ──< TicketAttachment
support.Ticket ──< TicketStatusHistory

finance.Currency
payments.PaymentGateway

notifications.NotificationTemplate
notifications.Notification
notifications.NotificationPreference

audit.AuditLog
```

---

## 5. State Machines

### 5.1 Order (CustomerOrder / VendorOrder)

```
CREATED
  │
  ▼
PAYMENT_PENDING ──► PAYMENT_FAILED ──► PAYMENT_PENDING (retry)
  │
  ▼
PAID
  │
  ▼
CONFIRMED
  │
  ▼
PROCESSING
  │
  ▼
SHIPPED
  │
  ▼
DELIVERED
  │
  ▼
COMPLETED
```

Terminal / branch states:
- `CANCELLED` — from CREATED, PAYMENT_PENDING, PAYMENT_FAILED, PAID (pre-shipment)
- `PARTIALLY_CANCELLED` — item-level cancellation after PAID
- `RETURN_REQUESTED` — from DELIVERED/COMPLETED
- `PARTIALLY_RETURNED` — some items returned
- `RETURNED` — all items returned

**Allowed transitions (who can perform):**

| From | To | Actor |
|------|----|-------|
| CREATED | PAYMENT_PENDING | System (checkout) |
| PAYMENT_PENDING | PAYMENT_FAILED | System (gateway) |
| PAYMENT_FAILED | PAYMENT_PENDING | Customer (retry) |
| PAYMENT_PENDING | PAID | System (payment webhook) |
| PAID | CONFIRMED | System (auto) / Admin |
| CONFIRMED | PROCESSING | Vendor |
| PROCESSING | SHIPPED | Vendor (creates shipment) |
| SHIPPED | DELIVERED | System (tracking) / Vendor |
| DELIVERED | COMPLETED | System (auto after return window) |
| any pre-shipment | CANCELLED | Customer / Vendor / Admin |
| DELIVERED | RETURN_REQUESTED | Customer |
| RETURN_REQUESTED | PARTIALLY_RETURNED / RETURNED | System (return flow) |

### 5.2 Payment

```
INITIATED
  │
  ├──► AUTHORIZED ──► CAPTURED ──► COMPLETED
  │        │
  │        └──► FAILED
  │
  └──► TIMEOUT ──► FAILED

CAPTURED ──► REFUNDED
CAPTURED ──► PARTIALLY_REFUNDED
```

### 5.3 Return

```
REQUESTED
  │
  ▼
UNDER_REVIEW
  │
  ├──► APPROVED ──► PICKUP_SCHEDULED ──► RECEIVED ──► INSPECTED ──► REFUND_INITIATED ──► REFUNDED
  │
  └──► REJECTED

REQUESTED / UNDER_REVIEW ──► CANCELLED (customer)
```

### 5.4 Refund

```
INITIATED ──► PROCESSING ──► COMPLETED
                  │
                  └──► FAILED ──► PROCESSING (retry)
```

### 5.5 Shipment

```
CREATED ──► READY ──► PICKED_UP ──► IN_TRANSIT ──► OUT_FOR_DELIVERY ──► DELIVERED
  │
  └──► CANCELLED

OUT_FOR_DELIVERY ──► FAILED_DELIVERY ──► RETURNED
```

### 5.6 Settlement

```
PENDING ──► CALCULATED ──► APPROVED ──► PAID
                  │
                  └──► FAILED
```

---

## 6. Database Constraints & Indexes

### 6.1 Constraints

**Unique:**
- `User.email`
- `Category.slug`, `Product.slug`, `Vendor.slug`
- `VendorListing(vendor, product)`
- `SKU(listing, variant)`, `SKU.sku_code`
- `StockLevel(sku, warehouse)`
- `CartItem(cart, sku)`
- `CustomerOrder.order_number`, `VendorOrder(customer_order, vendor)`
- `OrderItem(vendor_order, sku)`
- `Payment.idempotency_key`
- `Coupon.code`, `CouponUsage(coupon, order)`
- `Review(product, customer)`
- `NotificationPreference(user, event, channel)`
- `JournalEntry.entry_number`

**Check:**
- `StockLevel.available_qty >= 0`, `reserved_qty >= 0`, `damaged_qty >= 0`
- `OrderItem.quantity > 0`, `unit_price >= 0`
- `Review.rating BETWEEN 1 AND 5`
- `JournalEntryLine.debit >= 0`, `credit >= 0`, and `(debit > 0) != (credit > 0)`
- `Settlement.net_payable >= 0`
- `CartItem.quantity > 0`

**Foreign keys:** All FKs use `ON DELETE PROTECT` for financial/order records (never cascade-delete money). Catalog entities may use `CASCADE` where appropriate (e.g., deleting a ProductVariant removes its images).

### 6.2 Indexes

| Table | Index | Purpose |
|-------|-------|---------|
| `Product` | `(category_id, is_active)` | Category browsing |
| `Product` | `name` (GIN trigram) | Search |
| `SKU` | `(listing_id, status)` | Vendor catalog queries |
| `SKU` | `selling_price` | Price sorting |
| `StockLevel` | `(sku_id, warehouse_id)` | Inventory lookups (already unique) |
| `InventoryTransaction` | `(sku_id, created_at)` | Ledger history |
| `InventoryTransaction` | `(reference_type, reference_id)` | Polymorphic lookups |
| `CustomerOrder` | `(customer_id, placed_at)` | Customer order history |
| `CustomerOrder` | `(status, placed_at)` | Admin order filtering |
| `VendorOrder` | `(vendor_id, status)` | Vendor dashboard |
| `VendorOrder` | `(customer_order_id)` | Order detail |
| `OrderItem` | `(vendor_order_id)` | Order items |
| `Payment` | `(order_id)` | Payment lookup |
| `Payment` | `(gateway_payment_id)` | Webhook matching |
| `Refund` | `(payment_id)` | Refund history |
| `Settlement` | `(vendor_id, period_start)` | Settlement periods |
| `AuditLog` | `(entity, entity_id)` | Entity audit trail |
| `AuditLog` | `(actor_id, created_at)` | Actor audit trail |
| `Coupon` | `(code)` | Coupon redemption (already unique) |
| `Review` | `(product_id, status)` | Product reviews |

---

## 7. API Specification

### 7.1 Conventions

- Base URL: `/api/v1/`
- Authentication: JWT (access + refresh) via `djangorestframework-simplejwt`
- Pagination: `page` / `page_size` query params (default 20, max 100)
- Filtering: `?category=`, `?vendor=`, `?min_price=`, `?max_price=`, `?sort=price|rating|newest`
- Errors: `{"detail": "message", "code": "ERROR_CODE", "field_errors": {...}}`
- Idempotency: `Idempotency-Key` header on POST/PATCH for payments, orders, refunds
- Versioning: URL path versioning (`/api/v1/`)

### 7.2 Public Endpoints (no auth)

| Method | Path | Purpose |
|--------|------|---------|
| GET | `/api/v1/products/` | List products (filter/sort/paginate) |
| GET | `/api/v1/products/{id}/` | Product detail with variants, images, vendor listings |
| GET | `/api/v1/categories/` | Category tree |
| GET | `/api/v1/search/?q=` | Full-text search (PostgreSQL, later Elasticsearch) |
| GET | `/api/v1/vendors/{id}/` | Public vendor profile |
| GET | `/api/v1/products/{id}/reviews/` | Public reviews |

### 7.3 Auth Endpoints

| Method | Path | Auth | Purpose |
|--------|------|------|---------|
| POST | `/api/v1/auth/register/` | None | Customer registration |
| POST | `/api/v1/auth/login/` | None | Login (returns JWT) |
| POST | `/api/v1/auth/refresh/` | None | Refresh JWT |
| POST | `/api/v1/auth/logout/` | JWT | Logout (blacklist token) |
| POST | `/api/v1/auth/verify-email/` | None | Email verification |
| POST | `/api/v1/auth/reset-password/` | None | Request password reset |
| POST | `/api/v1/auth/reset-password/confirm/` | None | Confirm password reset |
| POST | `/api/v1/auth/change-password/` | JWT | Change password |
| POST | `/api/v1/auth/2fa/enable/` | JWT | Enable TOTP 2FA |
| POST | `/api/v1/auth/2fa/verify/` | JWT | Verify 2FA code |

### 7.4 Customer Endpoints (JWT, role=CUSTOMER)

| Method | Path | Purpose |
|--------|------|---------|
| GET/PATCH | `/api/v1/me/` | Profile |
| GET/POST | `/api/v1/me/addresses/` | Address book |
| GET/PUT/DELETE | `/api/v1/me/addresses/{id}/` | Address CRUD |
| GET/POST | `/api/v1/cart/` | View/add to cart |
| PATCH/DELETE | `/api/v1/cart/items/{id}/` | Update/remove cart item |
| POST | `/api/v1/cart/migrate/` | Merge guest cart on login |
| GET | `/api/v1/wishlist/` | Wishlist |
| POST | `/api/v1/checkout/` | Create order from cart (recalculates everything) |
| GET | `/api/v1/orders/` | My orders |
| GET | `/api/v1/orders/{id}/` | Order detail (owner only) |
| POST | `/api/v1/orders/{id}/cancel/` | Cancel order/items |
| POST | `/api/v1/orders/{id}/returns/` | Request return |
| GET | `/api/v1/orders/{id}/invoice/` | Download invoice PDF |
| GET | `/api/v1/returns/` | My returns |
| GET | `/api/v1/refunds/` | My refunds |
| POST | `/api/v1/products/{id}/reviews/` | Submit review (verified purchase required) |
| GET/PATCH | `/api/v1/notifications/preferences/` | Notification preferences |

### 7.5 Vendor Endpoints (JWT, role=VENDOR + VendorUser)

| Method | Path | Purpose |
|--------|------|---------|
| GET/PATCH | `/api/v1/vendor/profile/` | Vendor profile |
| GET/POST | `/api/v1/vendor/users/` | Manage vendor staff |
| GET/POST | `/api/v1/vendor/products/` | List/create listings |
| GET/PUT/DELETE | `/api/v1/vendor/products/{id}/` | Manage listing |
| GET/POST | `/api/v1/vendor/skus/` | Manage SKUs/pricing |
| GET/POST | `/api/v1/vendor/inventory/` | Stock levels |
| POST | `/api/v1/vendor/inventory/adjust/` | Stock adjustment |
| POST | `/api/v1/vendor/inventory/transfer/` | Warehouse transfer |
| GET | `/api/v1/vendor/orders/` | Vendor orders |
| GET | `/api/v1/vendor/orders/{id}/` | Order detail (vendor only) |
| POST | `/api/v1/vendor/orders/{id}/ship/` | Create shipment |
| GET | `/api/v1/vendor/shipments/` | Shipments |
| GET | `/api/v1/vendor/returns/` | Return requests |
| POST | `/api/v1/vendor/returns/{id}/inspect/` | Inspect return |
| GET | `/api/v1/vendor/settlements/` | Settlements |
| GET | `/api/v1/vendor/payouts/` | Payouts |
| GET | `/api/v1/vendor/invoices/` | Vendor invoices |
| GET | `/api/v1/vendor/dashboard/` | Vendor dashboard aggregates |

### 7.6 Admin Endpoints (JWT, role=ADMIN/STAFF)

| Method | Path | Purpose |
|--------|------|---------|
| GET/POST | `/api/v1/admin/vendors/` | Manage vendors |
| POST | `/api/v1/admin/vendors/{id}/approve/` | Approve vendor |
| POST | `/api/v1/admin/vendors/{id}/suspend/` | Suspend vendor |
| GET/POST | `/api/v1/admin/products/` | Manage products |
| GET/POST | `/api/v1/admin/categories/` | Manage categories |
| GET | `/api/v1/admin/orders/` | All orders |
| POST | `/api/v1/admin/orders/{id}/cancel/` | Admin cancel |
| GET | `/api/v1/admin/refunds/` | All refunds |
| POST | `/api/v1/admin/refunds/{id}/approve/` | Approve manual refund |
| GET | `/api/v1/admin/settlements/` | All settlements |
| POST | `/api/v1/admin/settlements/{id}/approve/` | Approve settlement |
| GET | `/api/v1/admin/dashboard/` | Platform dashboard |
| GET | `/api/v1/admin/audit-logs/` | Audit log viewer |
| GET/POST | `/api/v1/admin/promotions/` | Manage promotions |
| GET/POST | `/api/v1/admin/reviews/moderation/` | Review moderation |

### 7.7 Payment Webhooks

| Method | Path | Auth | Purpose |
|--------|------|------|---------|
| POST | `/api/v1/webhooks/payments/{gateway}/` | Gateway signature | Payment success/failure |
| POST | `/api/v1/webhooks/refunds/{gateway}/` | Gateway signature | Refund status |
| POST | `/api/v1/webhooks/shipments/{courier}/` | Courier signature | Tracking updates |

Webhook handlers verify gateway signatures, are idempotent (dedupe by gateway event ID), and never trust the payload amount — they reconcile against the stored `Payment` record.

---

## 8. Security / Permission Architecture

### 8.1 Authentication

- **JWT (access + refresh)** via `djangorestframework-simplejwt`
- Access token TTL: 15 minutes
- Refresh token TTL: 7 days (rotating, blacklisted on reuse)
- Optional TOTP 2FA via `django-otp`
- Email verification required before checkout
- Login rate limiting: 5 attempts / 15 min per email+IP; lockout after 10 failures
- Password hashing: Argon2

### 8.2 Authorization

**Role hierarchy:**
```
ADMIN > STAFF > VENDOR (per-vendor) > CUSTOMER > GUEST
```

**Permission model:**
- `IsAuthenticated` — any signed-in user
- `IsCustomer` — role=CUSTOMER
- `IsVendorUser` — role=VENDOR + active VendorUser membership
- `IsVendorOwner` — VendorUser role=OWNER
- `IsVendorManager` — OWNER or MANAGER
- `IsVendorInventory` — OWNER, MANAGER, or INVENTORY
- `IsVendorFinance` — OWNER, MANAGER, or FINANCE
- `IsAdmin` — is_staff or is_superuser

**Object-level permissions (IDOR protection):**
- Customer can only access their own orders, returns, refunds, addresses, reviews
- Vendor users can only access their own vendor's orders, inventory, settlements, products
- Admin can access everything
- Implemented via `get_queryset()` filtering + `get_object()` ownership checks in every view

**Vendor user role matrix:**

| Action | Owner | Manager | Inventory | Finance | Support |
|--------|-------|---------|-----------|---------|---------|
| Manage vendor profile | ✅ | ✅ | ❌ | ❌ | ❌ |
| Manage vendor users | ✅ | ❌ | ❌ | ❌ | ❌ |
| Manage products/SKUs | ✅ | ✅ | ✅ | ❌ | ❌ |
| Manage inventory | ✅ | ✅ | ✅ | ❌ | ❌ |
| Process orders/shipments | ✅ | ✅ | ❌ | ❌ | ✅ |
| Handle returns | ✅ | ✅ | ❌ | ❌ | ✅ |
| View settlements/payouts | ✅ | ✅ | ❌ | ✅ | ❌ |
| View vendor invoices | ✅ | ✅ | ❌ | ✅ | ❌ |

### 8.3 Security Controls

| Concern | Mitigation |
|---------|-----------|
| CSRF | JWT in Authorization header (no cookies) → CSRF not applicable; if cookies used, enforce CSRF |
| CORS | Restrict to frontend origin(s); no wildcard with credentials |
| Rate limiting | `django-ratelimit` on auth, checkout, payment, webhook endpoints |
| SQL injection | Django ORM (parameterized queries) |
| XSS | DRF JSON serialization (no HTML rendering); React escapes by default |
| File upload | Validate MIME type, size, magic bytes; store in private S3 bucket; serve via signed URLs |
| SSRF | Never fetch user-supplied URLs server-side |
| Webhook security | Verify gateway signature (HMAC), verify IP allowlist, idempotency keys |
| Payment verification | Never trust frontend; reconcile webhook amount against stored Payment |
| IDOR | Object-level permission checks on every detail/update endpoint |
| Sensitive data | Encrypt bank account numbers at rest; never log full card/PAN data |
| Secrets | Environment variables / secret manager; never in code |
| Password | Argon2, minimum 8 chars, breached-password check |

---

## 9. Transaction & Concurrency Strategy

### 9.1 Inventory Concurrency

**Problem:** Two customers simultaneously checkout the last unit of a SKU.

**Solution:** Use `SELECT ... FOR UPDATE` row locking within an atomic transaction:

```python
with transaction.atomic():
    stock = StockLevel.objects.select_for_update().get(sku=sku, warehouse=warehouse)
    if stock.available_qty < requested_qty:
        raise InsufficientStockError()
    stock.available_qty -= requested_qty
    stock.reserved_qty += requested_qty
    stock.save()
    InventoryTransaction.objects.create(...)
```

**Inventory behavior by event:**

| Event | Action |
|-------|--------|
| Add to cart | No inventory change (cart is transient) |
| Start checkout | Reserve stock (`RESERVATION` transaction, `StockReservation` record, 15-min expiry) |
| Payment succeeds | Convert reservation to sale (`SALE` transaction, decrement reserved, increment sold) |
| Payment fails | Release reservation (`RESERVATION_RELEASE`) |
| Customer cancels | Release reservation if pre-payment; if post-payment, create refund + release |
| Order shipped | No inventory change (already deducted at payment) |
| Customer returns | `RETURN` transaction (increment available) |

### 9.2 Checkout Transaction

```
BEGIN
  1. Lock cart items
  2. Recalculate all prices server-side (product, discount, tax, shipping)
  3. Validate coupon (usage limits, dates, min order value)
  4. Reserve inventory for all SKUs (row locks)
  5. Create CustomerOrder + VendorOrders + OrderItems (with snapshots)
  6. Create Payment record (idempotency key)
  7. Clear cart
COMMIT
```

If any step fails, the entire transaction rolls back — no partial orders, no orphaned reservations.

### 9.3 Payment Webhook Transaction

```
BEGIN
  1. Verify gateway signature
  2. Check idempotency (gateway event ID already processed?)
  3. Lock Payment row (select_for_update)
  4. Verify webhook amount == Payment.amount
  5. Update Payment status
  6. Update CustomerOrder status (PAYMENT_PENDING → PAID)
  7. Convert stock reservations → sales
  8. Create journal entries (customer payment, vendor payable, commission, fees)
  9. Trigger invoice generation (Celery)
COMMIT
```

### 9.4 Refund Transaction

```
BEGIN
  1. Lock Payment row
  2. Validate refund amount <= captured amount - already refunded
  3. Create Refund + RefundItem records
  4. Call gateway refund API
  5. On success: update Refund status, create journal entries
  6. On failure: mark Refund FAILED, schedule retry (Celery)
COMMIT
```

### 9.5 Settlement Generation (Celery task)

```
BEGIN
  1. Select all COMPLETED VendorOrders in period not yet settled
  2. Lock settlement period (advisory lock or unique constraint)
  3. For each VendorOrder: compute commission (from stored snapshot, not current config)
  4. Create Settlement + SettlementItems
  5. Create journal entries (vendor payable, commission revenue)
COMMIT
```

### 9.6 Coupon Usage Concurrency

- `CouponUsage` has `unique(coupon, order)` constraint
- Usage limit check: `SELECT COUNT(*) FROM coupon_usage WHERE coupon_id = X` inside the checkout transaction with `select_for_update` on the Coupon row
- This prevents two concurrent checkouts from both using the last available coupon usage

---

## 10. Implementation Roadmap

### Phase 1 — Foundation (Week 1–2)
- [ ] PostgreSQL setup, Django project restructure into domain apps
- [ ] Custom User model, JWT auth, email verification, password reset
- [ ] Role-based permissions (customer/vendor/admin)
- [ ] Audit log infrastructure
- [ ] Basic error handling, pagination, filtering framework

### Phase 2 — Catalog & Vendors (Week 3–4)
- [ ] Categories, brands, products, attributes, variants
- [ ] Vendor profiles, vendor users, vendor documents
- [ ] Vendor listings, SKUs, pricing
- [ ] Product images (S3 upload/download)
- [ ] Public product browsing/search APIs

### Phase 3 — Cart & Checkout (Week 5–6)
- [ ] Guest/session cart, cart migration
- [ ] Inventory ledger, stock levels, reservations
- [ ] Checkout flow (server-side price calculation)
- [ ] Order creation (CustomerOrder + VendorOrder + OrderItem)
- [ ] Order state machine + status history

### Phase 4 — Payments & Orders (Week 7–8)
- [ ] Payment gateway integration (initiate, authorize, capture)
- [ ] Webhook handling (idempotent, signature-verified)
- [ ] Order management (cancel, partial cancel)
- [ ] Shipping (shipments, couriers, tracking)
- [ ] Customer order APIs

### Phase 5 — Returns, Refunds, Finance (Week 9–10)
- [ ] Return request flow + inspection
- [ ] Refund processing (full/partial, gateway refunds)
- [ ] Double-entry ledger (journal entries)
- [ ] Vendor settlements + payouts
- [ ] Invoices (customer + vendor, PDF generation)

### Phase 6 — Reviews, Promotions, Notifications (Week 11–12)
- [ ] Reviews with verified purchase
- [ ] Promotion/coupon engine
- [ ] Notification system (Celery + email/SMS/push/in-app)
- [ ] Notification preferences

### Phase 7 — Dashboards & Reporting (Week 13–14)
- [ ] Materialized aggregate tables
- [ ] Celery aggregation tasks
- [ ] Customer/vendor/admin dashboard APIs
- [ ] Admin audit log viewer

### Phase 8 — Hardening & Scale (Week 15–16)
- [ ] Rate limiting, throttling, security audit
- [ ] Load testing, query optimization
- [ ] Elasticsearch integration (replace PostgreSQL search)
- [ ] CDN for images, signed URL expiry
- [ ] Production deployment (Docker, CI/CD)

---

## 11. Confirmed Business Rules

All business rules have been confirmed by the product owner. See **[`docs/business-rules.md`](business-rules.md)** for the complete, confirmed decisions covering:

1. **Tax model** — Configurable per-SKU and per-order; inclusive/exclusive; per-vendor remittance
2. **Shipping cost** — 5 configurable strategies (flat order, flat vendor, per-item, weight, free); return shipping bearer configurable
3. **Commission** — Per-vendor default, per-category override, per-SKU override; priority: SKU > Category > Vendor
4. **Cancellation window** — Platform default 24h; vendor-configurable
5. **Return window** — Platform default 7 days; vendor-configurable; non-returnable categories
6. **Refund timing** — Vendor-configurable (after inspection / on approval); escalations via support tickets
7. **Settlement period** — Default bi-weekly; vendor-configurable; min payout ₹100
8. **Payment gateways** — Razorpay, Cashfree, PayU + COD + manual bank transfer with proof
9. **Vendor KYC** — PAN, Aadhaar, GSTIN, CIN, bank proof; manual admin review
10. **Product approval** — Auto-publish after KYC; admin can flag/remove listings
11. **Guest cart** — Server-side, 30-day expiry, merged on login
12. **Reviews** — Verified purchase only (delivered orders)
13. **Currency** — Multi-currency display with live exchange rates; base INR
14. **Order/invoice numbers** — Platform format + vendor-customizable prefixes/suffixes
15. **Admin roles** — Granular sub-roles (Super, Finance, Catalog, Support, Vendor, Analytics) with separate dashboards
16. **Support ticketing** — New `support` app for escalations and disputes
17. **Price lists** — Wholesale, festive, clearance; bulk pricing tiers
18. **Festive sales** — Campaigns (FESTIVE/FLASH/CATEGORY/VENDOR) with banners
19. **Multi-currency** — Live exchange rate sync via Celery
20. **Vendor invoices** — Customizable branding (logo, prefix/suffix, footer, theme)
21. **Role dashboards** — Customer, vendor, admin, and staff-specific dashboards
22. **Staff login** — Separate secure login with mandatory 2FA and stricter rate limiting
23. **Storefront** — Standard e-commerce landing page with product grid, search, filters, sort
