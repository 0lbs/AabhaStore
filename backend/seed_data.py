"""Create a safe, repeatable realistic demo dataset for local PostgreSQL use."""

import os
from datetime import timedelta
from decimal import Decimal

import django

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
django.setup()

from django.db import transaction
from django.utils import timezone
from django.utils.text import slugify

from api.accounts.models import Address, User
from api.cart.models import Cart, CartItem
from api.catalog.models import Brand, Category, Product, ProductAttribute, ProductAttributeValue, ProductVariant
from api.finance.models import Currency
from api.inventory.models import InventoryTransaction, StockLevel, Warehouse
from api.orders.models import CustomerOrder, OrderItem, OrderStatusHistory, VendorOrder
from api.payments.models import Payment, PaymentGateway, PaymentTransaction
from api.promotions.models import Coupon, Promotion
from api.returns.models import ReturnReason
from api.reviews.models import Review
from api.vendors.models import Vendor, VendorAddress, VendorListing, VendorUser, SKU


# ---------------------------------------------------------------------------
# Realistic catalog data
# ---------------------------------------------------------------------------

CATEGORIES = [
    ('Electronics', 'electronics'),
    ('Fashion', 'fashion'),
    ('Home & Kitchen', 'home-kitchen'),
    ('Beauty & Personal Care', 'beauty-personal-care'),
    ('Sports & Outdoors', 'sports-outdoors'),
    ('Books & Stationery', 'books-stationery'),
    ('Toys & Games', 'toys-games'),
    ('Grocery & Gourmet', 'grocery-gourmet'),
    ('Automotive', 'automotive'),
    ('Health & Wellness', 'health-wellness'),
]

BRANDS = [
    'Samsung', 'Apple', 'Sony', 'Nike', 'Adidas', 'Puma', 'LG', 'Philips',
    'Pigeon', 'Prestige', 'Himalaya', 'Dabur', 'Lakme', 'Loreal',
    'Yonex', 'Cosco', 'Penguin', 'Scholastic', 'Lego', 'Hot Wheels',
    'Tata', 'Amul', 'Britannia', 'Bosch', '3M', 'Dettol', 'Himalaya Wellness',
]

# (category_index, brand_index, name, description, base_price)
PRODUCTS = [
    # Electronics (0)
    (0, 0, 'Samsung Galaxy S24 5G', 'Flagship smartphone with 8GB RAM, 128GB storage, 50MP camera and 6.2" AMOLED display.', 79999),
    (0, 1, 'Apple iPhone 15', '6.1" Super Retina XDR display, A16 Bionic chip, 48MP main camera, 128GB storage.', 69900),
    (0, 2, 'Sony WH-1000XM5 Headphones', 'Industry-leading noise cancellation, 30-hour battery life, Hi-Res audio.', 29990),
    (0, 0, 'Samsung 55" Crystal 4K Smart TV', '55-inch 4K UHD smart TV with Crystal Processor 4K, HDR10+, built-in Alexa.', 45990),
    (0, 6, 'LG 7kg Front Load Washing Machine', '7kg capacity, AI Direct Drive, 6 Motion DD, Steam technology, 5-star energy rating.', 28990),
    # Fashion (1)
    (1, 3, 'Nike Air Max 270 Running Shoes', 'Iconic Air Max cushioning, breathable mesh upper, stylish design for everyday wear.', 9995),
    (1, 4, 'Adidas Ultraboost 22', 'Responsive Boost midsole, Primeknit upper, energy-returning running shoes.', 13999),
    (1, 5, 'Puma RS-X Retro Sneakers', 'Retro-inspired chunky sneakers with cushioned midsole and bold colorways.', 7999),
    (1, 3, 'Nike Dri-FIT Training T-Shirt', 'Moisture-wicking Dri-FIT fabric, breathable, perfect for workouts.', 1995),
    (1, 4, 'Adidas Originals Track Jacket', 'Classic 3-Stripes track jacket, soft cotton blend, timeless streetwear.', 3499),
    # Home & Kitchen (2)
    (2, 7, 'Philips Air Fryer HD9200', '4.1L capacity, Rapid Air technology, 7 preset menus, fat-free cooking.', 7999),
    (2, 9, 'Prestige Pressure Cooker 5L', 'Hard anodized body, 5-litre capacity, induction compatible, 5-year warranty.', 2499),
    (2, 8, 'Pigeon Electric Kettle 1.5L', 'Stainless steel body, auto shut-off, boil-dry protection, 1500W.', 999),
    (2, 7, 'Philips Mixer Grinder 750W', '750W motor, 3 stainless steel jars, 3-speed control, durable blades.', 3299),
    (2, 9, 'Prestige Non-Stick Cookware Set', '5-piece non-stick cookware set, induction compatible, even heat distribution.', 3999),
    # Beauty & Personal Care (3)
    (3, 10, 'Himalaya Neem Face Wash', 'Natural neem extract, deep cleanses, prevents acne, suitable for all skin types.', 199),
    (3, 11, 'Dabur Red Toothpaste', 'Ayurvedic formula with laung and pudina, fights germs, fresh breath.', 99),
    (3, 12, 'Lakme 9 to 5 Foundation', 'Long-lasting liquid foundation, SPF 15, natural matte finish.', 599),
    (3, 13, 'Loreal Paris Shampoo 650ml', 'Nourishing shampoo with arginine, repairs damaged hair, salon quality.', 499),
    (3, 10, 'Himalaya Purifying Neem Pack', 'Deep-cleansing face pack, removes impurities, controls oil, 100g.', 149),
    # Sports & Outdoors (4)
    (4, 14, 'Yonex Badminton Racquet', 'Graphite frame, lightweight, perfect for beginners and intermediate players.', 2499),
    (4, 15, 'Cosco Cricket Bat', 'English willow, full-size, with protective cover, ideal for club cricket.', 3999),
    (4, 14, 'Yonex Shuttlecocks (Pack of 10)', 'Premium feather shuttlecocks, consistent flight, tournament grade.', 899),
    (4, 15, 'Cosco Football Size 5', 'Machine-stitched, water-resistant, official size 5, great grip.', 1299),
    (4, 14, 'Yonex Sports Bag', 'Large capacity sports duffel bag, multiple compartments, durable.', 1999),
    # Books & Stationery (5)
    (5, 16, 'The Alchemist - Paulo Coelho', 'International bestseller about following your dreams, a timeless classic.', 299),
    (5, 17, 'Harry Potter Box Set', 'Complete 7-book box set, illustrated covers, magical reading experience.', 3999),
    (5, 16, 'Atomic Habits - James Clear', 'Proven framework for building good habits and breaking bad ones.', 499),
    (5, 17, 'Scholastic Encyclopedia Set', 'Children encyclopedia set, colorful illustrations, educational.', 2499),
    (5, 16, 'Rich Dad Poor Dad', 'Personal finance classic, learn how to make money work for you.', 399),
    # Toys & Games (6)
    (6, 18, 'LEGO Classic Creative Bricks', '1500-piece building set, endless creative possibilities, ages 4+.', 3499),
    (6, 19, 'Hot Wheels 20-Car Pack', '20 die-cast cars, assorted designs, collectible, ages 3+.', 1999),
    (6, 18, 'LEGO Technic Race Car', 'Advanced building set, working steering, realistic details, ages 9+.', 4999),
    (6, 19, 'Hot Wheels Track Set', 'Looping track set with launcher, exciting stunts, ages 5+.', 2499),
    (6, 18, 'LEGO City Police Station', 'Modular police station, minifigures, vehicles, ages 6+.', 5999),
    # Grocery & Gourmet (7)
    (7, 20, 'Tata Salt 1kg', 'Iodized crystal salt, pure and hygienic, essential for every kitchen.', 28),
    (7, 21, 'Amul Butter 500g', 'Creamy, delicious butter made from fresh milk, perfect for cooking.', 275),
    (7, 22, 'Britannia Good Day Biscuits', 'Buttery, crunchy biscuits, family pack, perfect with tea.', 120),
    (7, 21, 'Amul Cheese Slices 200g', 'Processed cheese slices, perfect for sandwiches and burgers.', 160),
    (7, 20, 'Tata Tea Gold 500g', 'Premium CTC tea, rich aroma, strong brew, 500g pack.', 250),
    # Automotive (8)
    (8, 23, 'Bosch Wiper Blades (Pair)', 'Silent operation, clear visibility, fits most cars, easy install.', 899),
    (8, 24, '3M Car Care Kit', 'Complete car care kit with polish, wax, and cleaning supplies.', 1499),
    (8, 23, 'Bosch Car Battery 12V', 'Maintenance-free, high cranking power, long service life.', 5999),
    (8, 24, '3M Car Air Freshener', 'Long-lasting fresh scent, eliminates odors, easy clip-on.', 299),
    (8, 23, 'Bosch Spark Plugs (Set of 4)', 'Iridium-tipped, better fuel efficiency, smoother engine performance.', 1999),
    # Health & Wellness (9)
    (9, 25, 'Dettol Antiseptic Liquid 550ml', 'Trusted protection against germs, first aid, personal hygiene.', 199),
    (9, 26, 'Himalaya Wellness Ashwagandha', 'Natural stress relief, improves energy, 60 capsules.', 399),
    (9, 25, 'Dettol Hand Sanitizer 200ml', 'Kills 99.9% germs, aloe vera enriched, non-sticky.', 149),
    (9, 26, 'Himalaya Wellness Chyawanprash', 'Immunity booster, 100% ayurvedic, 500g jar.', 299),
    (9, 25, 'Dettol Liquid Handwash 750ml', 'Gentle on hands, kills 99.9% germs, refreshing fragrance.', 249),
]


def refresh_legacy_catalog():
    """Rename the old synthetic fixture without deleting customer data."""
    legacy_state = (
        Category.objects.filter(name__startswith='Demo Category').exists()
        or Product.objects.filter(slug__startswith='demo-product-').exists()
    )
    if not legacy_state:
        return 0

    categories = list(Category.objects.filter(parent__isnull=True).order_by('id'))
    brands = list(Brand.objects.order_by('id'))
    legacy_products = list(Product.objects.order_by('id')[:len(PRODUCTS)])
    vendor_names = [
        'TechMart', 'FashionHub', 'HomeEssentials', 'BeautyBazaar', 'SportZone',
        'BookWorld', 'ToyKingdom', 'FreshMart', 'AutoPartsPro', 'WellnessStore',
    ]

    for index, (name, slug) in enumerate(CATEGORIES):
        if index >= len(categories):
            break
        category = categories[index]
        category.name = name
        category.slug = slug
        category.is_active = True
        category.save(update_fields=['name', 'slug', 'is_active'])

    for category in categories[len(CATEGORIES):]:
        if category.name.startswith('Demo Category'):
            category.is_active = False
            category.save(update_fields=['is_active'])

    for index, name in enumerate(BRANDS):
        if index >= len(brands):
            break
        brand = brands[index]
        brand.name = name
        brand.slug = slugify(name)
        brand.save(update_fields=['name', 'slug'])

    for index, (category_index, brand_index, name, description, base_price) in enumerate(PRODUCTS):
        if index >= len(legacy_products) or category_index >= len(categories) or brand_index >= len(brands):
            break
        product = legacy_products[index]
        product.category = categories[category_index]
        product.brand = brands[brand_index]
        product.name = name
        product.slug = slugify(name)
        product.description = description
        product.save(update_fields=['category', 'brand', 'name', 'slug', 'description'])
        price = Decimal(base_price)
        for sku in SKU.objects.filter(listing__product=product):
            sku.selling_price = price
            sku.mrp = price * Decimal('1.25')
            sku.save(update_fields=['selling_price', 'mrp'])

    legacy_vendors = list(Vendor.objects.order_by('id')[:len(vendor_names)])
    for index, vendor in enumerate(legacy_vendors):
        vendor.name = vendor_names[index]
        vendor.slug = slugify(vendor_names[index])
        vendor.description = f'{vendor_names[index]} - trusted marketplace seller.'
        vendor.save(update_fields=['name', 'slug', 'description'])

    return min(len(legacy_products), len(PRODUCTS))


def create_demo_user(index, role=User.Role.CUSTOMER):
    phone_prefix = '9900' if role == User.Role.CUSTOMER else '9800'
    user = User(
        email=f'{role.lower()}{index:03d}@example.test',
        first_name='Demo',
        last_name=f'{role.title()} {index:03d}',
        phone=f'+91{phone_prefix}{index:06d}',
        role=role,
        email_verified_at=timezone.now(),
    )
    # Demo records never introduce a known password into a deployable system.
    user.set_unusable_password()
    user.save()
    return user


def seed():
    refreshed = refresh_legacy_catalog()
    if refreshed:
        return f'Refreshed {refreshed} legacy products with realistic catalog data.'
    if Product.objects.filter(slug__startswith='demo-product-').exists():
        return 'Demo data already exists; no records were created.'
    if Product.objects.exists():
        return 'Catalog is not empty; refusing to add demo data.'

    with transaction.atomic():
        colors = ProductAttribute.objects.create(name='Color')
        color_values = [
            ProductAttributeValue.objects.create(attribute=colors, value=value)
            for value in ('Black', 'Blue', 'Green', 'Red', 'White')
        ]

        categories = [
            Category.objects.create(name=name, slug=slug, sort_order=index)
            for index, (name, slug) in enumerate(CATEGORIES, start=1)
        ]
        brands = [
            Brand.objects.create(name=name, slug=name.lower().replace(' ', '-').replace('&', 'and'))
            for name in BRANDS
        ]
        customers = [create_demo_user(index) for index in range(1, 11)]
        vendor_users = [create_demo_user(index, User.Role.VENDOR) for index in range(1, 11)]

        for index, customer in enumerate(customers, start=1):
            Address.objects.create(
                user=customer, label='Home', line1=f'{index} MG Road',
                city='Bengaluru', state='Karnataka', postal_code=f'560{index:03d}',
                phone=customer.phone, is_default=True,
            )
            Address.objects.create(
                user=customer, label='Work', line1=f'{index} Residency Road',
                city='Bengaluru', state='Karnataka', postal_code=f'560{index:03d}',
                phone=customer.phone, is_default=False,
            )

        vendors, warehouses = [], []
        vendor_names = ['TechMart', 'FashionHub', 'HomeEssentials', 'BeautyBazaar', 'SportZone',
                        'BookWorld', 'ToyKingdom', 'FreshMart', 'AutoPartsPro', 'WellnessStore']
        for index in range(1, 11):
            vendor = Vendor.objects.create(
                name=vendor_names[index - 1], slug=f'demo-vendor-{index:03d}',
                description=f'{vendor_names[index - 1]} - trusted marketplace seller.',
                status=Vendor.Status.ACTIVE, commission_percent=Decimal('5.00'),
            )
            VendorUser.objects.create(vendor=vendor, user=vendor_users[index - 1], role=VendorUser.Role.OWNER)
            VendorAddress.objects.create(
                vendor=vendor, label='Warehouse', line1=f'{index} Commerce Road',
                city='Bengaluru', state='Karnataka', postal_code=f'560{index:03d}', is_registered_office=True,
            )
            warehouses.append(Warehouse.objects.create(
                vendor=vendor, name=f'{vendor_names[index - 1]} Warehouse', address_line1=f'{index} Commerce Road',
                city='Bengaluru', state='Karnataka', postal_code=f'560{index:03d}',
            ))
            vendors.append(vendor)

        products, skus = [], []
        for index, (cat_idx, brand_idx, name, desc, base_price) in enumerate(PRODUCTS, start=1):
            product = Product.objects.create(
                category=categories[cat_idx], brand=brands[brand_idx],
                name=name, slug=f'demo-product-{index:03d}',
                description=desc,
            )
            variant = ProductVariant.objects.create(product=product, sku_code=f'VAR-{index:03d}')
            variant.attribute_values.add(color_values[(index - 1) % len(color_values)])
            # Assign each product to a vendor (rotate through vendors)
            vendor = vendors[(index - 1) % len(vendors)]
            listing = VendorListing.objects.create(
                vendor=vendor, product=product, status=VendorListing.Status.ACTIVE,
                is_featured=index <= 10,
            )
            price = Decimal(base_price)
            sku = SKU.objects.create(
                listing=listing, variant=variant, sku_code=f'SKU-{index:03d}',
                mrp=price * Decimal('1.25'), selling_price=price, tax_percent=Decimal('18.00'),
                weight_grams=500,
            )
            StockLevel.objects.create(sku=sku, warehouse=warehouses[(index - 1) % len(warehouses)], available_qty=100 + index)
            InventoryTransaction.objects.create(
                sku=sku, warehouse=warehouses[(index - 1) % len(warehouses)],
                transaction_type=InventoryTransaction.TransactionType.STOCK_IN,
                quantity=100 + index, balance_after=100 + index, reference_type='DEMO_SEED', reference_id=str(index),
            )
            products.append(product)
            skus.append(sku)

        now = timezone.now()
        promotions = []
        for index in range(1, 6):
            promotion = Promotion.objects.create(
                name=f'Festive Sale {index}', discount_type=Promotion.DiscountType.PERCENTAGE,
                discount_value=Decimal('10.00'), scope=Promotion.Scope.ORDER,
                starts_at=now, ends_at=now + timedelta(days=30), usage_limit=100,
            )
            Coupon.objects.create(promotion=promotion, code=f'FESTIVE{index}')
            promotions.append(promotion)

        PaymentGateway.objects.get_or_create(name=PaymentGateway.Name.RAZORPAY, defaults={'is_active': True})
        for index, customer in enumerate(customers, start=1):
            sku = skus[index - 1]
            product = products[index - 1]
            vendor = vendors[(index - 1) % len(vendors)]
            total = sku.selling_price
            snapshot = {
                'label': 'Home', 'line1': f'{index} MG Road', 'city': 'Bengaluru',
                'state': 'Karnataka', 'postal_code': f'560{index:03d}', 'country': 'India', 'phone': customer.phone,
            }
            CartItem.objects.create(cart=Cart.objects.create(user=customer), sku=sku, quantity=1)
            order = CustomerOrder.objects.create(
                order_number=f'ORD-{index:04d}', customer=customer, status=CustomerOrder.Status.COMPLETED,
                items_subtotal=total, grand_total=total, billing_address_snapshot=snapshot, shipping_address_snapshot=snapshot,
            )
            vendor_order = VendorOrder.objects.create(
                customer_order=order, vendor=vendor, vendor_order_number=f'VO-{index:04d}',
                status=VendorOrder.Status.COMPLETED, items_subtotal=total, vendor_total=total,
                commission_amount=total * Decimal('0.05'), net_payable=total * Decimal('0.95'),
            )
            item = OrderItem.objects.create(
                vendor_order=vendor_order, sku=sku, product_name_snapshot=product.name,
                variant_label_snapshot=sku.variant_label_snapshot, sku_code_snapshot=sku.sku_code,
                unit_price=total, mrp=sku.mrp, tax_percent=sku.tax_percent, quantity=1, line_total=total,
                status=OrderItem.Status.DELIVERED,
            )
            OrderStatusHistory.objects.create(order=order, vendor_order=vendor_order, previous_status='CREATED', new_status='COMPLETED')
            payment = Payment.objects.create(order=order, gateway=PaymentGateway.Name.RAZORPAY, amount=total, status=Payment.Status.COMPLETED)
            PaymentTransaction.objects.create(
                payment=payment, transaction_type=PaymentTransaction.TransactionType.CAPTURE,
                gateway_transaction_id=f'PAY-{index:04d}', amount=total, status=PaymentTransaction.Status.SUCCESS,
            )
            Review.objects.create(
                product=product, customer=customer, vendor_order_item=item, rating=(index % 5) + 1,
                title=f'Great product - {product.name}', body='Excellent quality and fast delivery. Highly recommended!',
                is_verified_purchase=True, status=Review.Status.APPROVED,
            )

        for index, reason in enumerate(['Damaged on arrival', 'Wrong item delivered', 'Size too small', 'Changed my mind', 'Quality not as expected'], start=1):
            ReturnReason.objects.create(name=reason, sort_order=index)
        for code, symbol, name, rate, base in (
            ('INR', '₹', 'Indian Rupee', Decimal('1'), True),
            ('USD', '$', 'US Dollar', Decimal('0.012'), False),
            ('EUR', '€', 'Euro', Decimal('0.011'), False),
        ):
            Currency.objects.create(code=code, symbol=symbol, name=name, exchange_rate=rate, is_base=base)

    return f'Created {len(PRODUCTS)} products across {len(CATEGORIES)} categories.'


def main():
    print(seed())


if __name__ == '__main__':
    main()