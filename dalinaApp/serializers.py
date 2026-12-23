from django.contrib.auth import get_user_model
from django.db import transaction
from rest_framework import serializers

from dalinaApp.models import (
    AdminTracking,
    Category,
    ContactUs,
    Customer,
    HallInquiry,
    Order,
    OrderItem,
    Product,
    Tag,
)


class CategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = Category
        fields = ['id', 'title', 'description', 'image', 'status', 'created_at']
        read_only_fields = ['id', 'created_at']

    def validate_title(self, value):
        qs = Category.objects.filter(title=value)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError('Category with this title already exists.')
        return value


class TagSerializer(serializers.ModelSerializer):
    class Meta:
        model = Tag
        fields = ['id', 'title', 'status', 'created_at']
        read_only_fields = ['id', 'created_at']

    def validate_title(self, value):
        qs = Tag.objects.filter(title=value)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError('Tag with this title already exists.')
        return value


class ProductSerializer(serializers.ModelSerializer):
    category_title = serializers.ReadOnlyField(source='category.title')
    tag_details = TagSerializer(source='tags', many=True, read_only=True)
    day_wise = serializers.ListField(
        child=serializers.ChoiceField(choices=Product.DAY_CHOICES),
        allow_empty=False,
        required=False,
        default=['all'],
    )
    discount_price = serializers.DecimalField(
        max_digits=10,
        decimal_places=2,
        required=False,
        allow_null=True,
    )

    class Meta:
        model = Product
        fields = [
            'id',
            'category',
            'category_title',
            'tags',
            'tag_details',
            'title',
            'description',
            'ingredients',
            'allergen',
            'status',
            'day_wise',
            'image',
            'price',
            'discount_price',
            'price_unit',
            'created_at',
        ]
        read_only_fields = ['id', 'created_at']

    def to_internal_value(self, data):
        if hasattr(data, 'copy'):
            data = data.copy()
        if data.get('discount_price') in ('', 'null', 'None', None) and 'discount_price' in data:
            data['discount_price'] = None
        return super().to_internal_value(data)

    def validate_day_wise(self, value):
        seen = []
        for day in value:
            d = day.lower()
            if d not in seen:
                seen.append(d)
        return seen

    def validate(self, attrs):
        price = attrs.get('price', getattr(self.instance, 'price', None))
        discount_price = attrs.get('discount_price', getattr(self.instance, 'discount_price', None))
        if discount_price is not None:
            if discount_price < 0:
                raise serializers.ValidationError({'discount_price': 'Discount price cannot be negative.'})
            if price is not None and discount_price > price:
                raise serializers.ValidationError({'discount_price': 'Discount price cannot exceed price.'})
        return attrs


class CustomerSerializer(serializers.ModelSerializer):
    class Meta:
        model = Customer
        fields = ['id', 'name', 'phone_number', 'created_at']
        read_only_fields = ['id', 'created_at']

    def validate_phone_number(self, value):
        qs = Customer.objects.filter(phone_number=value)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError('Customer with this phone number already exists.')
        return value


class OrderItemSerializer(serializers.ModelSerializer):
    product_title = serializers.ReadOnlyField(source='product.title')
    product_image = serializers.ImageField(source='product.image', read_only=True)
    product_price = serializers.ReadOnlyField(source='product.price')
    product_discount_price = serializers.ReadOnlyField(source='product.discount_price')
    product_price_unit = serializers.ReadOnlyField(source='product.price_unit')

    class Meta:
        model = OrderItem
        fields = [
            'id',
            'product',
            'product_title',
            'product_image',
            'product_price',
            'product_discount_price',
            'product_price_unit',
            'quantity',
        ]
        read_only_fields = ['id']

    def validate_quantity(self, value):
        if value < 1:
            raise serializers.ValidationError('Quantity must be at least 1.')
        return value


class OrderSerializer(serializers.ModelSerializer):
    customer = serializers.PrimaryKeyRelatedField(
        queryset=Customer.objects.all(),
        required=False,
        allow_null=True,
    )
    phone_number = serializers.CharField(write_only=True, required=False, allow_blank=False)
    customer_name = serializers.CharField(write_only=True, required=False, allow_blank=True)
    customer_detail = CustomerSerializer(source='customer', read_only=True)
    items = OrderItemSerializer(many=True)

    class Meta:
        model = Order
        fields = [
            'id',
            'customer',
            'customer_detail',
            'phone_number',
            'customer_name',
            'items',
            'status',
            'pickup_remark',
            'created_at',
        ]
        read_only_fields = ['id', 'created_at']

    def validate_items(self, value):
        if not value:
            raise serializers.ValidationError('At least one product item is required.')
        return value

    def validate_day_wise(self, value):
        seen = []
        for day in value:
            d = day.lower()
            if d not in seen:
                seen.append(d)
        return seen

    def validate(self, attrs):
        customer = attrs.get('customer')
        phone_number = attrs.get('phone_number')
        customer_name = attrs.get('customer_name', '').strip()

        if self.instance is None and customer is None and not phone_number:
            raise serializers.ValidationError(
                'Provide either "customer" ID or "phone_number" (with "customer_name" for new customers).'
            )

        if customer is None and phone_number:
            existing = Customer.objects.filter(phone_number=phone_number).first()
            if existing is None and not customer_name:
                raise serializers.ValidationError(
                    {'customer_name': 'Customer name is required when registering a new phone number.'}
                )
        return attrs

    @transaction.atomic
    def create(self, validated_data):
        items_data = validated_data.pop('items')
        phone_number = validated_data.pop('phone_number', None)
        customer_name = validated_data.pop('customer_name', '').strip()
        customer = validated_data.get('customer')

        if customer is None and phone_number:
            customer, _ = Customer.objects.get_or_create(
                phone_number=phone_number,
                defaults={'name': customer_name},
            )
            validated_data['customer'] = customer

        order = Order.objects.create(**validated_data)
        OrderItem.objects.bulk_create([
            OrderItem(order=order, **item_data) for item_data in items_data
        ])
        return order

    @transaction.atomic
    def update(self, instance, validated_data):
        items_data = validated_data.pop('items', None)
        validated_data.pop('phone_number', None)
        validated_data.pop('customer_name', None)

        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        instance.save()

        if items_data is not None:
            instance.items.all().delete()
            OrderItem.objects.bulk_create([
                OrderItem(order=instance, **item_data) for item_data in items_data
            ])
        return instance


class HallInquirySerializer(serializers.ModelSerializer):
    class Meta:
        model = HallInquiry
        fields = ['id', 'name', 'phone_number', 'booking_date', 'message', 'status', 'created_at']
        read_only_fields = ['id', 'created_at']


class ContactUsSerializer(serializers.ModelSerializer):
    class Meta:
        model = ContactUs
        fields = ['id', 'name', 'phone_number', 'message', 'status', 'ip_address', 'created_at']
        read_only_fields = ['id', 'ip_address', 'created_at']


class AdminTrackingSerializer(serializers.ModelSerializer):
    admin_username = serializers.ReadOnlyField(source='admin_user.username')

    class Meta:
        model = AdminTracking
        fields = [
            'id',
            'admin_user',
            'admin_username',
            'action',
            'model_name',
            'object_id',
            'description',
            'changes',
            'created_at',
        ]
        read_only_fields = fields


class WebsiteMenuProductSerializer(serializers.ModelSerializer):
    tags = TagSerializer(many=True, read_only=True)

    class Meta:
        model = Product
        fields = [
            'id',
            'title',
            'description',
            'ingredients',
            'allergen',
            'day_wise',
            'image',
            'price',
            'discount_price',
            'price_unit',
            'tags',
        ]


class WebsiteMenuCategorySerializer(serializers.ModelSerializer):
    products = WebsiteMenuProductSerializer(many=True, read_only=True)

    class Meta:
        model = Category
        fields = ['id', 'title', 'description', 'image', 'products']


class WebsiteMenuResponseSerializer(serializers.Serializer):
    day = serializers.CharField()
    categories = WebsiteMenuCategorySerializer(many=True)


class HomeCategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = Category
        fields = ['id', 'title', 'description', 'image']


class HomeTagSerializer(serializers.ModelSerializer):
    class Meta:
        model = Tag
        fields = ['id', 'title']


class HomeProductSerializer(serializers.ModelSerializer):
    category_title = serializers.ReadOnlyField(source='category.title')
    tags = HomeTagSerializer(many=True, read_only=True)

    class Meta:
        model = Product
        fields = [
            'id',
            'category',
            'category_title',
            'title',
            'description',
            'ingredients',
            'allergen',
            'day_wise',
            'image',
            'price',
            'discount_price',
            'price_unit',
            'tags',
        ]


class HomePageResponseSerializer(serializers.Serializer):
    day = serializers.CharField()
    categories = HomeCategorySerializer(many=True)
    tags = HomeTagSerializer(many=True)
    best_sellers = HomeProductSerializer(many=True)


class AdminLoginSerializer(serializers.Serializer):
    email = serializers.EmailField(required=False, allow_blank=True)
    username = serializers.CharField(required=False, allow_blank=True)
    password = serializers.CharField(write_only=True)

    def validate_day_wise(self, value):
        seen = []
        for day in value:
            d = day.lower()
            if d not in seen:
                seen.append(d)
        return seen

    def validate(self, attrs):
        email = attrs.get('email', '').strip()
        username = attrs.get('username', '').strip()
        password = attrs.get('password')

        if not email and not username:
            raise serializers.ValidationError('Provide either "email" or "username".')

        User = get_user_model()
        user = None
        if email:
            user = User.objects.filter(email__iexact=email).first()
        elif username:
            user = User.objects.filter(username=username).first()

        if user is None or not user.check_password(password):
            raise serializers.ValidationError('Invalid credentials.')

        if not user.is_active:
            raise serializers.ValidationError('User account is disabled.')

        attrs['user'] = user
        return attrs


class AdminUserInfoSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    username = serializers.CharField()
    email = serializers.EmailField()
    is_staff = serializers.BooleanField()
    is_superuser = serializers.BooleanField()


class AdminLoginResponseSerializer(serializers.Serializer):
    access = serializers.CharField()
    refresh = serializers.CharField()
    token = serializers.CharField()
    user = AdminUserInfoSerializer()
