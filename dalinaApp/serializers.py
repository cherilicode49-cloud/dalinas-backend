from django.db import transaction
from rest_framework import serializers

from dalinaApp.models import (
    AdminTracking,
    Category,
    Customer,
    HallInquiry,
    Order,
    OrderItem,
    Product,
    ProductImage,
    Tag,
)


class CategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = Category
        fields = ['id', 'title', 'description', 'status', 'created_at']
        read_only_fields = ['id', 'created_at']


class TagSerializer(serializers.ModelSerializer):
    class Meta:
        model = Tag
        fields = ['id', 'title', 'status', 'created_at']
        read_only_fields = ['id', 'created_at']


class ProductImageSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProductImage
        fields = ['id', 'image', 'created_at']
        read_only_fields = ['id', 'created_at']


class ProductSerializer(serializers.ModelSerializer):
    category_title = serializers.ReadOnlyField(source='category.title')
    tag_details = TagSerializer(source='tags', many=True, read_only=True)
    images = ProductImageSerializer(many=True, read_only=True)
    uploaded_images = serializers.ListField(
        child=serializers.ImageField(),
        write_only=True,
        required=False,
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
            'status',
            'day_wise',
            'images',
            'uploaded_images',
            'price',
            'discount_price',
            'created_at',
        ]
        read_only_fields = ['id', 'created_at']

    def validate(self, attrs):
        price = attrs.get('price', getattr(self.instance, 'price', None))
        discount_price = attrs.get('discount_price', getattr(self.instance, 'discount_price', None))
        if discount_price is not None:
            if discount_price < 0:
                raise serializers.ValidationError({'discount_price': 'Discount price cannot be negative.'})
            if price is not None and discount_price > price:
                raise serializers.ValidationError({'discount_price': 'Discount price cannot exceed price.'})
        return attrs

    def create(self, validated_data):
        uploaded_images = validated_data.pop('uploaded_images', [])
        tags = validated_data.pop('tags', [])
        product = Product.objects.create(**validated_data)
        if tags:
            product.tags.set(tags)
        for img in uploaded_images:
            ProductImage.objects.create(product=product, image=img)
        return product

    def update(self, instance, validated_data):
        uploaded_images = validated_data.pop('uploaded_images', None)
        tags = validated_data.pop('tags', None)
        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        instance.save()
        if tags is not None:
            instance.tags.set(tags)
        if uploaded_images:
            for img in uploaded_images:
                ProductImage.objects.create(product=instance, image=img)
        return instance


class CustomerSerializer(serializers.ModelSerializer):
    class Meta:
        model = Customer
        fields = ['id', 'name', 'phone_number', 'created_at']
        read_only_fields = ['id', 'created_at']


class OrderItemSerializer(serializers.ModelSerializer):
    product_title = serializers.ReadOnlyField(source='product.title')
    product_price = serializers.ReadOnlyField(source='product.price')
    product_discount_price = serializers.ReadOnlyField(source='product.discount_price')

    class Meta:
        model = OrderItem
        fields = ['id', 'product', 'product_title', 'product_price', 'product_discount_price', 'quantity']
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
            'pickup_remark',
            'created_at',
        ]
        read_only_fields = ['id', 'created_at']

    def validate_items(self, value):
        if not value:
            raise serializers.ValidationError('At least one product item is required.')
        return value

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
        fields = ['id', 'name', 'phone_number', 'booking_date', 'created_at']
        read_only_fields = ['id', 'created_at']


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
    images = ProductImageSerializer(many=True, read_only=True)

    class Meta:
        model = Product
        fields = [
            'id',
            'title',
            'description',
            'day_wise',
            'price',
            'discount_price',
            'tags',
            'images',
        ]


class WebsiteMenuCategorySerializer(serializers.ModelSerializer):
    products = WebsiteMenuProductSerializer(many=True, read_only=True)

    class Meta:
        model = Category
        fields = ['id', 'title', 'description', 'products']


class WebsiteMenuResponseSerializer(serializers.Serializer):
    day = serializers.CharField()
    categories = WebsiteMenuCategorySerializer(many=True)
