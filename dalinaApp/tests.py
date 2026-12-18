from io import BytesIO
from unittest.mock import patch
import datetime

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image
from rest_framework import status
from rest_framework.test import APITestCase

from dalinaApp.models import (
    AdminTracking,
    Category,
    ContactUs,
    Customer,
    HallInquiry,
    Order,
    Product,
    Tag,
)


def make_test_image(name='test.png'):
    buf = BytesIO()
    Image.new('RGB', (10, 10), color='red').save(buf, format='PNG')
    buf.seek(0)
    return SimpleUploadedFile(name, buf.read(), content_type='image/png')


class DalinaAPITests(APITestCase):
    def setUp(self):
        User = get_user_model()
        self.master = User.objects.create_superuser(
            username='masteradmin',
            email='admin@dalinas.local',
            password='Dalina@1234',
        )
        self.client.force_authenticate(user=self.master)

    def test_unauthenticated_rejected(self):
        self.client.force_authenticate(user=None)
        resp = self.client.get('/api/admin/categories/')
        self.assertEqual(resp.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_category_tag_product_and_admin_tracking(self):
        # Create category with image via multipart form-data
        cat_resp = self.client.post('/api/admin/categories/', {
            'title': 'Pizzas',
            'description': 'Wood fired pizzas',
            'image': make_test_image('cat.png'),
            'status': True,
        }, format='multipart')
        self.assertEqual(cat_resp.status_code, status.HTTP_201_CREATED)
        self.assertIsNotNone(cat_resp.data['image'])
        cat_id = cat_resp.data['id']

        # Create multiple tags
        t1 = self.client.post('/api/admin/tags/', {'title': 'Veg', 'status': True}, format='json')
        t2 = self.client.post('/api/admin/tags/', {'title': 'Bestseller', 'status': True}, format='json')
        self.assertEqual(t1.status_code, status.HTTP_201_CREATED)
        self.assertEqual(t2.status_code, status.HTTP_201_CREATED)

        # Create product with multiple tags, multiple days, and a single image
        prod_resp = self.client.post('/api/admin/products/', {
            'category': cat_id,
            'tags': [t1.data['id'], t2.data['id']],
            'title': 'Margherita',
            'description': 'Classic cheese pizza',
            'status': True,
            'day_wise': ['mon', 'wed'],
            'price': '250.00',
            'discount_price': '220.00',
            'image': make_test_image('p1.png'),
        }, format='multipart')
        self.assertEqual(prod_resp.status_code, status.HTTP_201_CREATED)
        prod_id = prod_resp.data['id']
        self.assertEqual(len(prod_resp.data['tags']), 2)
        self.assertEqual(prod_resp.data['day_wise'], ['mon', 'wed'])
        self.assertIsNotNone(prod_resp.data['image'])

        # Update product price -> should log PRICE_UPDATE in AdminTracking
        patch_resp = self.client.patch(f'/api/admin/products/{prod_id}/', {
            'price': '299.00',
        }, format='json')
        self.assertEqual(patch_resp.status_code, status.HTTP_200_OK)

        price_track = AdminTracking.objects.filter(
            model_name='Product',
            object_id=prod_id,
            action='PRICE_UPDATE',
        ).first()
        self.assertIsNotNone(price_track)
        self.assertEqual(price_track.admin_user, self.master)
        self.assertEqual(price_track.changes['price']['old'], '250.00')
        self.assertEqual(price_track.changes['price']['new'], '299.00')

        # AdminTracking endpoint lists the recorded actions (paginated)
        track_resp = self.client.get('/api/admin/tracking/')
        self.assertEqual(track_resp.status_code, status.HTTP_200_OK)
        self.assertGreaterEqual(track_resp.data['count'], 5)
        self.assertGreaterEqual(len(track_resp.data['results']), 5)

        # Delete product -> should log DELETE
        del_resp = self.client.delete(f'/api/admin/products/{prod_id}/')
        self.assertEqual(del_resp.status_code, status.HTTP_204_NO_CONTENT)
        self.assertTrue(
            AdminTracking.objects.filter(model_name='Product', object_id=prod_id, action='DELETE').exists()
        )

    def test_product_discount_price_validation(self):
        cat = Category.objects.create(title='Drinks')
        resp = self.client.post('/api/admin/products/', {
            'category': cat.id,
            'title': 'Cold Coffee',
            'price': '100.00',
            'discount_price': '150.00',
        }, format='json')
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)

        # Updating discount_price to null (JSON) and empty/null (multipart) should be accepted
        prod = Product.objects.create(
            category=cat,
            title='Cold Coffee',
            price='100.00',
            discount_price='80.00',
            day_wise=['all'],
        )
        patch_null = self.client.patch(
            f'/api/admin/products/{prod.id}/',
            {'discount_price': None},
            format='json',
        )
        self.assertEqual(patch_null.status_code, status.HTTP_200_OK)
        self.assertIsNone(patch_null.data['discount_price'])

        prod.discount_price = '80.00'
        prod.save()
        patch_empty_form = self.client.patch(
            f'/api/admin/products/{prod.id}/',
            {'discount_price': ''},
            format='multipart',
        )
        self.assertEqual(patch_empty_form.status_code, status.HTTP_200_OK)
        self.assertIsNone(patch_empty_form.data['discount_price'])

    def test_order_auto_create_and_reuse_customer_by_phone(self):
        cat = Category.objects.create(title='Mains')
        product1 = Product.objects.create(
            category=cat,
            title='Paneer Tikka',
            price='300.00',
            day_wise=['fri'],
        )
        product2 = Product.objects.create(
            category=cat,
            title='Garlic Naan',
            price='60.00',
            day_wise=['all'],
        )

        # 1. Public customer endpoint (no auth required) with new phone number & multiple products
        self.client.force_authenticate(user=None)
        order1 = self.client.post('/api/customer/orders/', {
            'phone_number': '9876543210',
            'customer_name': 'Aarav',
            'items': [
                {'product': product1.id, 'quantity': 2},
                {'product': product2.id, 'quantity': 4},
            ],
            'pickup_remark': 'Extra spicy',
        }, format='json')
        self.assertEqual(order1.status_code, status.HTTP_201_CREATED)
        self.assertEqual(Customer.objects.count(), 1)
        customer_id = order1.data['customer']
        self.assertEqual(order1.data['customer_detail']['name'], 'Aarav')
        self.assertEqual(len(order1.data['items']), 2)

        # 2. Existing phone number -> reuses existing customer.id without creating duplicate
        self.client.force_authenticate(user=self.master)
        order2 = self.client.post('/api/admin/orders/', {
            'phone_number': '9876543210',
            'items': [
                {'product': product1.id, 'quantity': 1},
            ],
            'pickup_remark': 'Counter pickup',
        }, format='json')
        self.assertEqual(order2.status_code, status.HTTP_201_CREATED)
        self.assertEqual(Customer.objects.count(), 1)
        self.assertEqual(order2.data['customer'], customer_id)
        self.assertEqual(Order.objects.count(), 2)

        # 3. New phone number without customer_name -> 400 error
        bad_order = self.client.post('/api/admin/orders/', {
            'phone_number': '9999999999',
            'items': [{'product': product1.id, 'quantity': 1}],
        }, format='json')
        self.assertEqual(bad_order.status_code, status.HTTP_400_BAD_REQUEST)

        # 4. Empty items list -> 400 error
        empty_items = self.client.post('/api/admin/orders/', {
            'phone_number': '9876543210',
            'items': [],
        }, format='json')
        self.assertEqual(empty_items.status_code, status.HTTP_400_BAD_REQUEST)

        # 5. Default status is 'pending'; update status & filter all/pending/delivered/cancelled
        self.assertEqual(order1.data['status'], 'pending')
        self.assertEqual(order2.data['status'], 'pending')

        patch_deliv = self.client.patch(f"/api/admin/orders/{order1.data['id']}/", {'status': 'delivered'}, format='json')
        self.assertEqual(patch_deliv.status_code, status.HTTP_200_OK)
        self.assertEqual(patch_deliv.data['status'], 'delivered')

        self.assertEqual(self.client.get('/api/admin/orders/?status=all').data['count'], 2)
        self.assertEqual(self.client.get('/api/admin/orders/?status=pending').data['count'], 1)
        self.assertEqual(self.client.get('/api/admin/orders/?status=delivered').data['count'], 1)
        self.assertEqual(self.client.get('/api/admin/orders/?status=cancelled').data['count'], 0)

    def test_hall_inquiry(self):
        # Public website POST without authentication
        self.client.force_authenticate(user=None)
        resp = self.client.post('/api/customer/hall-inquiries/', {
            'name': 'Riya',
            'phone_number': '9123456780',
            'booking_date': '2026-12-25',
        }, format='json')
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)
        self.assertEqual(resp.data['status'], 'pending')
        self.assertEqual(HallInquiry.objects.count(), 1)

        # Admin GET requires authentication
        unauth_list = self.client.get('/api/admin/hall-inquiries/')
        self.assertEqual(unauth_list.status_code, status.HTTP_401_UNAUTHORIZED)

        self.client.force_authenticate(user=self.master)
        auth_list = self.client.get('/api/admin/hall-inquiries/')
        self.assertEqual(auth_list.status_code, status.HTTP_200_OK)
        self.assertEqual(auth_list.data['count'], 1)
        self.assertEqual(len(auth_list.data['results']), 1)

        patch_resp = self.client.patch(
            f"/api/admin/hall-inquiries/{resp.data['id']}/",
            {'status': 'completed'},
            format='json',
        )
        self.assertEqual(patch_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(patch_resp.data['status'], 'completed')
        self.assertEqual(self.client.get('/api/admin/hall-inquiries/?status=completed').data['count'], 1)
        self.assertEqual(self.client.get('/api/admin/hall-inquiries/?status=pending').data['count'], 0)

    def test_pagination_default_10_and_desc_order(self):
        for i in range(1, 16):
            Category.objects.create(title=f'Category {i:02d}', status=True)

        resp = self.client.get('/api/admin/categories/')
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(resp.data['count'], 15)
        self.assertEqual(len(resp.data['results']), 10)
        self.assertIsNotNone(resp.data['next'])
        self.assertEqual(resp.data['results'][0]['title'], 'Category 15')

        page2 = self.client.get('/api/admin/categories/?page=2')
        self.assertEqual(page2.status_code, status.HTTP_200_OK)
        self.assertEqual(len(page2.data['results']), 5)

    def test_contact_us(self):
        self.client.force_authenticate(user=None)
        resp = self.client.post(
            '/api/customer/contact-us/',
            {
                'name': 'Karan',
                'phone_number': '9876500001',
                'message': 'Need catering quote for 50 guests.',
            },
            format='json',
            HTTP_X_FORWARDED_FOR='203.0.113.10, 10.0.0.1',
        )
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)
        self.assertEqual(resp.data['status'], 'pending')
        self.assertEqual(resp.data['ip_address'], '203.0.113.10')

        # Admin list & status update
        self.client.force_authenticate(user=self.master)
        list_resp = self.client.get('/api/admin/contact-us/')
        self.assertEqual(list_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(list_resp.data['count'], 1)

        patch_resp = self.client.patch(
            f"/api/admin/contact-us/{resp.data['id']}/",
            {'status': 'closed'},
            format='json',
        )
        self.assertEqual(patch_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(patch_resp.data['status'], 'closed')

    def test_product_list_filters_category_tags_days(self):
        c1 = Category.objects.create(title='Starters')
        c2 = Category.objects.create(title='Desserts')
        t_veg = Tag.objects.create(title='Veg')
        t_hot = Tag.objects.create(title='Spicy')

        p1 = Product.objects.create(category=c1, title='Spring Roll', price='120.00', day_wise=['mon', 'wed'])
        p1.tags.add(t_veg, t_hot)
        p2 = Product.objects.create(category=c2, title='Brownie', price='150.00', day_wise=['fri'])
        p2.tags.add(t_veg)

        self.assertEqual(self.client.get(f'/api/admin/products/?category={c1.id}').data['count'], 1)
        self.assertEqual(self.client.get(f'/api/admin/products/?tags={t_hot.id}').data['count'], 1)
        self.assertEqual(self.client.get('/api/admin/products/?day_wise=wed').data['count'], 1)
        self.assertEqual(self.client.get('/api/admin/products/?days=fri').data['count'], 1)
        self.assertEqual(
            self.client.get(f'/api/admin/products/?category={c1.id}&tags={t_veg.id}&days=mon').data['count'],
            1,
        )

    def test_website_home_api(self):
        cat = Category.objects.create(title='Signature', status=True)
        Category.objects.create(title='InactiveCat', status=False)
        Tag.objects.create(title='Chef Special', status=True)
        Tag.objects.create(title='HiddenTag', status=False)

        for i in range(1, 13):
            Product.objects.create(
                category=cat,
                title=f'Dish {i}',
                price='100.00',
                day_wise=['all'],
                status=True,
            )

        self.client.force_authenticate(user=None)
        resp = self.client.get('/api/home/')
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(len(resp.data['categories']), 1)
        self.assertEqual(len(resp.data['tags']), 1)
        self.assertEqual(len(resp.data['best_sellers']), 10)

    def test_website_menu_filters_price_tags_days_category(self):
        c1 = Category.objects.create(title='Mains', status=True)
        c2 = Category.objects.create(title='Beverages', status=True)
        t_veg = Tag.objects.create(title='Veg', status=True)
        t_spicy = Tag.objects.create(title='Spicy', status=True)

        p1 = Product.objects.create(category=c1, title='Paneer Bowl', price='250.00', discount_price='200.00', day_wise=['mon', 'wed'], status=True)
        p1.tags.add(t_veg, t_spicy)
        p2 = Product.objects.create(category=c1, title='Truffle Pasta', price='450.00', day_wise=['all'], status=True)
        p2.tags.add(t_veg)
        p3 = Product.objects.create(category=c2, title='Iced Tea', price='90.00', day_wise=['fri'], status=True)
        p3.tags.add(t_veg)

        self.client.force_authenticate(user=None)

        # Price range + tags + days
        resp = self.client.get(f'/api/menu/?days=wed&tags={t_spicy.id}&min_price=150&max_price=220')
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(len(resp.data['categories']), 1)
        self.assertEqual(resp.data['categories'][0]['products'][0]['title'], 'Paneer Bowl')

        # Category filter
        cat_resp = self.client.get(f'/api/menu/?day=all&category={c2.id}')
        self.assertEqual(cat_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(len(cat_resp.data['categories']), 1)
        self.assertEqual(cat_resp.data['categories'][0]['title'], 'Beverages')

    def test_soft_delete_all_modules(self):
        cat = Category.objects.create(title='SoftCat')
        tag = Tag.objects.create(title='SoftTag')
        prod = Product.objects.create(category=cat, title='SoftProd', price='100.00', day_wise=['all'])
        cust = Customer.objects.create(name='SoftCust', phone_number='9000011111')
        order = Order.objects.create(customer=cust)
        inq = HallInquiry.objects.create(name='SoftInq', phone_number='9000022222', booking_date='2026-12-30')
        contact = ContactUs.objects.create(name='SoftContact', phone_number='9000033333', message='Hi')

        for url in [
            f'/api/admin/products/{prod.id}/',
            f'/api/admin/tags/{tag.id}/',
            f'/api/admin/categories/{cat.id}/',
            f'/api/admin/orders/{order.id}/',
            f'/api/admin/customers/{cust.id}/',
            f'/api/admin/hall-inquiries/{inq.id}/',
            f'/api/admin/contact-us/{contact.id}/',
        ]:
            self.assertEqual(self.client.delete(url).status_code, status.HTTP_204_NO_CONTENT)

        # Excluded from default managers
        self.assertEqual(Category.objects.count(), 0)
        self.assertEqual(Tag.objects.count(), 0)
        self.assertEqual(Product.objects.count(), 0)
        self.assertEqual(Customer.objects.count(), 0)
        self.assertEqual(Order.objects.count(), 0)
        self.assertEqual(HallInquiry.objects.count(), 0)
        self.assertEqual(ContactUs.objects.count(), 0)

        # Preserved in all_objects with is_deleted=True
        self.assertEqual(Category.all_objects.filter(is_deleted=True).count(), 1)
        self.assertEqual(Product.all_objects.filter(is_deleted=True).count(), 1)
        self.assertEqual(Order.all_objects.filter(is_deleted=True).count(), 1)

        # Re-creating a soft-deleted unique title/phone succeeds
        recreated = self.client.post('/api/admin/categories/', {'title': 'SoftCat'}, format='json')
        self.assertEqual(recreated.status_code, status.HTTP_201_CREATED)

    def test_website_menu_category_and_day_wise(self):
        active_cat = Category.objects.create(title='Specials', status=True)
        inactive_cat = Category.objects.create(title='Hidden', status=False)
        empty_cat = Category.objects.create(title='EmptyToday', status=True)

        Product.objects.create(category=active_cat, title='Daily Soup', price='120.00', day_wise=['all'], status=True)
        Product.objects.create(category=active_cat, title='Wed Pasta', price='240.00', day_wise=['mon', 'wed'], status=True)
        Product.objects.create(category=active_cat, title='Fri Burger', price='190.00', day_wise=['fri'], status=True)
        Product.objects.create(category=active_cat, title='Disabled Dish', price='100.00', day_wise=['all'], status=False)
        Product.objects.create(category=inactive_cat, title='Hidden Dish', price='150.00', day_wise=['all'], status=True)
        Product.objects.create(category=empty_cat, title='Sun Only', price='200.00', day_wise=['sun'], status=True)

        # Public endpoint (no auth required): default returns all active categories & products
        self.client.force_authenticate(user=None)
        default_resp = self.client.get('/api/menu/')
        self.assertEqual(default_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(default_resp.data['day'], 'all')
        self.assertEqual(len(default_resp.data['categories']), 2)

        # ?day=today uses current system day (2026-12-16 is Wednesday -> 'wed')
        with patch('dalinaApp.views.timezone.localdate', return_value=datetime.date(2026, 12, 16)):
            resp = self.client.get('/api/menu/?day=today')

        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(resp.data['day'], 'wed')
        self.assertEqual(len(resp.data['categories']), 1)
        self.assertEqual(resp.data['categories'][0]['title'], 'Specials')
        titles = {p['title'] for p in resp.data['categories'][0]['products']}
        self.assertEqual(titles, {'Daily Soup', 'Wed Pasta'})

        # Optional ?day=fri override (includes 'all' + 'fri')
        fri_resp = self.client.get('/api/menu/?day=fri')
        self.assertEqual(fri_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(fri_resp.data['day'], 'fri')
        fri_titles = {p['title'] for p in fri_resp.data['categories'][0]['products']}
        self.assertEqual(fri_titles, {'Daily Soup', 'Fri Burger'})

        # ?day=all returns all active products across all days
        all_resp = self.client.get('/api/menu/?day=all')
        self.assertEqual(all_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(all_resp.data['day'], 'all')
        self.assertEqual(len(all_resp.data['categories']), 2)

    def test_admin_login_endpoint(self):
        self.client.force_authenticate(user=None)
        User = get_user_model()
        regular_user = User.objects.create_user(
            username='customer_user',
            email='user@dalinas.local',
            password='User@1234',
        )

        # 1. Login with email + password -> returns JWT access/refresh
        resp = self.client.post('/api/admin/login/', {
            'email': 'admin@dalinas.local',
            'password': 'Dalina@1234',
        }, format='json')
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertIn('access', resp.data)
        self.assertIn('refresh', resp.data)
        self.assertIn('token', resp.data)
        self.assertEqual(resp.data['user']['username'], 'masteradmin')
        self.assertTrue(resp.data['user']['is_staff'])

        # Authenticate with Authorization: Bearer <access>
        auth_resp = self.client.get(
            '/api/admin/categories/',
            HTTP_AUTHORIZATION=f"Bearer {resp.data['access']}",
        )
        self.assertEqual(auth_resp.status_code, status.HTTP_200_OK)

        # Refresh access token
        refresh_resp = self.client.post(
            '/api/admin/token/refresh/',
            {'refresh': resp.data['refresh']},
            format='json',
        )
        self.assertEqual(refresh_resp.status_code, status.HTTP_200_OK)
        self.assertIn('access', refresh_resp.data)

        # 2. Login with username + password
        resp2 = self.client.post('/api/admin/login/', {
            'username': 'masteradmin',
            'password': 'Dalina@1234',
        }, format='json')
        self.assertEqual(resp2.status_code, status.HTTP_200_OK)
        self.assertIn('access', resp2.data)

        # 3. Non-staff user rejected with 403
        non_admin_resp = self.client.post('/api/admin/login/', {
            'email': regular_user.email,
            'password': 'User@1234',
        }, format='json')
        self.assertEqual(non_admin_resp.status_code, status.HTTP_403_FORBIDDEN)

        # 4. Invalid password -> 400
        bad_resp = self.client.post('/api/admin/login/', {
            'email': 'admin@dalinas.local',
            'password': 'wrong',
        }, format='json')
        self.assertEqual(bad_resp.status_code, status.HTTP_400_BAD_REQUEST)
