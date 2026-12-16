from django.conf import settings
from django.db import models


class Category(models.Model):
    """Menu category for products."""

    title = models.CharField(max_length=255, unique=True)
    description = models.TextField(blank=True, default='')
    status = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name_plural = 'Categories'
        ordering = ['-created_at']

    def __str__(self):
        return self.title


class Tag(models.Model):
    """Tag that can be attached to multiple products."""

    title = models.CharField(max_length=100, unique=True)
    status = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return self.title


class Product(models.Model):
    """Menu product with category, multiple tags, day-wise availability, pricing, and images."""

    DAY_CHOICES = [
        ('all', 'All Days'),
        ('mon', 'Monday'),
        ('tue', 'Tuesday'),
        ('wed', 'Wednesday'),
        ('thu', 'Thursday'),
        ('fri', 'Friday'),
        ('sat', 'Saturday'),
        ('sun', 'Sunday'),
    ]

    category = models.ForeignKey(Category, on_delete=models.CASCADE, related_name='products')
    tags = models.ManyToManyField(Tag, blank=True, related_name='products')
    title = models.CharField(max_length=255)
    description = models.TextField(blank=True, default='')
    status = models.BooleanField(default=True)
    day_wise = models.CharField(max_length=10, choices=DAY_CHOICES, default='all')
    price = models.DecimalField(max_digits=10, decimal_places=2)
    discount_price = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return self.title


class ProductImage(models.Model):
    """Multiple images associated with a product."""

    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name='images')
    image = models.ImageField(upload_to='products/')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['created_at']

    def __str__(self):
        return f"Image for {self.product.title}"


class Customer(models.Model):
    """Customer identified uniquely by phone number."""

    name = models.CharField(max_length=255)
    phone_number = models.CharField(max_length=20, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.name} ({self.phone_number})"


class Order(models.Model):
    """Customer order supporting multiple products and pickup remark."""

    customer = models.ForeignKey(Customer, on_delete=models.CASCADE, related_name='orders')
    pickup_remark = models.TextField(blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"Order #{self.pk} - {self.customer.name}"


class OrderItem(models.Model):
    """Line item linking a product and quantity to an Order."""

    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name='items')
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name='order_items')
    quantity = models.PositiveIntegerField(default=1)

    def __str__(self):
        return f"{self.product.title} x{self.quantity} (Order #{self.order_id})"


class HallInquiry(models.Model):
    """Hall booking inquiry."""

    name = models.CharField(max_length=255)
    phone_number = models.CharField(max_length=20)
    booking_date = models.DateField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name_plural = 'Hall Inquiries'
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.name} - {self.booking_date}"


class AdminTracking(models.Model):
    """Audit log tracking admin actions such as menu additions and price updates."""

    ACTION_CHOICES = [
        ('CREATE', 'Create'),
        ('UPDATE', 'Update'),
        ('DELETE', 'Delete'),
        ('PRICE_UPDATE', 'Price Update'),
    ]

    admin_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='admin_tracks',
    )
    action = models.CharField(max_length=20, choices=ACTION_CHOICES)
    model_name = models.CharField(max_length=100)
    object_id = models.PositiveIntegerField(null=True, blank=True)
    description = models.TextField()
    changes = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"[{self.action}] {self.model_name} (#{self.object_id}) by {self.admin_user}"
