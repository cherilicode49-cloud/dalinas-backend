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
        resp = self.client.get('/api/categories/')
        self.assertEqual(resp.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_category_tag_product_and_admin_tracking(self):
        # Create category
        cat_resp = self.client.post('/api/categories/', {
            'title': 'Pizzas',
            'description': 'Wood fired pizzas',
            'status': True,
        }, format='json')
        self.assertEqual(cat_resp.status_code, status.HTTP_201_CREATED)
        cat_id = cat_resp.data['id']

        # Create multiple tags
        t1 = self.client.post('/api/tags/', {'title': 'Veg', 'status': True}, format='json')
        t2 = self.client.post('/api/tags/', {'title': 'Bestseller', 'status': True}, format='json')
        self.assertEqual(t1.status_code, status.HTTP_201_CREATED)
        self.assertEqual(t2.status_code, status.HTTP_201_CREATED)

        # Create product with multiple tags and multiple images
        prod_resp = self.client.post('/api/products/', {
            'category': cat_id,
            'tags': [t1.data['id'], t2.data['id']],
            'title': 'Margherita',
            'description': 'Classic cheese pizza',
            'status': True,
            'day_wise': 'all',
            'price': '250.00',
            'discount_price': '220.00',
            'uploaded_images': [make_test_image('p1.png'), make_test_image('p2.png')],
        }, format='multipart')
        self.assertEqual(prod_resp.status_code, status.HTTP_201_CREATED)
        prod_id = prod_resp.data['id']
        self.assertEqual(len(prod_resp.data['tags']), 2)
        self.assertEqual(len(prod_resp.data['images']), 2)

        # Update product price -> should log PRICE_UPDATE in AdminTracking
        patch_resp = self.client.patch(f'/api/products/{prod_id}/', {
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

        # AdminTracking endpoint lists the recorded actions
        track_resp = self.client.get('/api/admin-tracking/')
        self.assertEqual(track_resp.status_code, status.HTTP_200_OK)
        self.assertGreaterEqual(len(track_resp.data), 5)

        # Delete product -> should log DELETE
        del_resp = self.client.delete(f'/api/products/{prod_id}/')
        self.assertEqual(del_resp.status_code, status.HTTP_204_NO_CONTENT)
        self.assertTrue(
            AdminTracking.objects.filter(model_name='Product', object_id=prod_id, action='DELETE').exists()
        )

    def test_product_discount_price_validation(self):
        cat = Category.objects.create(title='Drinks')
        resp = self.client.post('/api/products/', {
            'category': cat.id,
            'title': 'Cold Coffee',
            'price': '100.00',
            'discount_price': '150.00',
        }, format='json')
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)

    def test_order_auto_create_and_reuse_customer_by_phone(self):
        cat = Category.objects.create(title='Mains')
        product1 = Product.objects.create(
            category=cat,
            title='Paneer Tikka',
            price='300.00',
            day_wise='fri',
        )
        product2 = Product.objects.create(
            category=cat,
            title='Garlic Naan',
            price='60.00',
            day_wise='all',
        )

        # 1. New phone number with multiple products -> creates Customer and OrderItems
        order1 = self.client.post('/api/orders/', {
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
        order2 = self.client.post('/api/orders/', {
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
        bad_order = self.client.post('/api/orders/', {
            'phone_number': '9999999999',
            'items': [{'product': product1.id, 'quantity': 1}],
        }, format='json')
        self.assertEqual(bad_order.status_code, status.HTTP_400_BAD_REQUEST)

        # 4. Empty items list -> 400 error
        empty_items = self.client.post('/api/orders/', {
            'phone_number': '9876543210',
            'items': [],
        }, format='json')
        self.assertEqual(empty_items.status_code, status.HTTP_400_BAD_REQUEST)

    def test_hall_inquiry(self):
        resp = self.client.post('/api/hall-inquiries/', {
            'name': 'Riya',
            'phone_number': '9123456780',
            'booking_date': '2026-12-25',
        }, format='json')
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)
        self.assertEqual(HallInquiry.objects.count(), 1)

    def test_website_menu_category_and_day_wise(self):
        active_cat = Category.objects.create(title='Specials', status=True)
        inactive_cat = Category.objects.create(title='Hidden', status=False)
        empty_cat = Category.objects.create(title='EmptyToday', status=True)

        Product.objects.create(category=active_cat, title='Daily Soup', price='120.00', day_wise='all', status=True)
        Product.objects.create(category=active_cat, title='Wed Pasta', price='240.00', day_wise='wed', status=True)
        Product.objects.create(category=active_cat, title='Fri Burger', price='190.00', day_wise='fri', status=True)
        Product.objects.create(category=active_cat, title='Disabled Dish', price='100.00', day_wise='all', status=False)
        Product.objects.create(category=inactive_cat, title='Hidden Dish', price='150.00', day_wise='all', status=True)
        Product.objects.create(category=empty_cat, title='Sun Only', price='200.00', day_wise='sun', status=True)

        # Public endpoint (no auth required)
        self.client.force_authenticate(user=None)

        # 2026-12-16 is a Wednesday -> 'wed'
        with patch('dalinaApp.views.timezone.localdate', return_value=datetime.date(2026, 12, 16)):
            resp = self.client.get('/api/menu/')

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
