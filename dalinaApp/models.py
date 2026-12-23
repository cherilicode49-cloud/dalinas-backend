from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils import timezone


class SoftDeleteManager(models.Manager):
    """Default manager that excludes soft-deleted records."""

    def get_queryset(self):
        return super().get_queryset().filter(is_deleted=False)


class SoftDeleteModel(models.Model):
    """Abstract base model providing soft-delete support."""

    is_deleted = models.BooleanField(default=False, db_index=True)
    deleted_at = models.DateTimeField(null=True, blank=True)

    objects = SoftDeleteManager()
    all_objects = models.Manager()

    class Meta:
        abstract = True

    def soft_delete(self):
        if not self.is_deleted:
            self.is_deleted = True
            self.deleted_at = timezone.now()
            self.save(update_fields=['is_deleted', 'deleted_at'])

    def delete(self, using=None, keep_parents=False):
        self.soft_delete()

    def hard_delete(self, using=None, keep_parents=False):
        super().delete(using=using, keep_parents=keep_parents)


class Category(SoftDeleteModel):
    """Menu category for products."""

    title = models.CharField(max_length=255)
    description = models.TextField(blank=True, default='')
    image = models.ImageField(upload_to='categories/', blank=True, null=True)
    status = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name_plural = 'Categories'
        ordering = ['-created_at']
        constraints = [
            models.UniqueConstraint(
                fields=['title'],
                condition=Q(is_deleted=False),
                name='unique_active_category_title',
            ),
        ]

    def __str__(self):
        return self.title


class Tag(SoftDeleteModel):
    """Tag that can be attached to multiple products."""

    title = models.CharField(max_length=100)
    status = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        constraints = [
            models.UniqueConstraint(
                fields=['title'],
                condition=Q(is_deleted=False),
                name='unique_active_tag_title',
            ),
        ]

    def __str__(self):
        return self.title


class Product(SoftDeleteModel):
    """Menu product with category, multiple tags, day-wise availability, pricing, and image."""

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
    ingredients = models.TextField(blank=True, default='')
    allergen = models.TextField(blank=True, default='')
    status = models.BooleanField(default=True)
    day_wise = models.JSONField(default=list)
    image = models.ImageField(upload_to='products/', blank=True, null=True)
    price = models.DecimalField(max_digits=10, decimal_places=2)
    discount_price = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    price_unit = models.CharField(max_length=50, default='per plate')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return self.title


class Customer(SoftDeleteModel):
    """Customer identified uniquely by phone number among active records."""

    name = models.CharField(max_length=255)
    phone_number = models.CharField(max_length=20)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        constraints = [
            models.UniqueConstraint(
                fields=['phone_number'],
                condition=Q(is_deleted=False),
                name='unique_active_customer_phone',
            ),
        ]

    def __str__(self):
        return f"{self.name} ({self.phone_number})"


class Order(SoftDeleteModel):
    """Customer order supporting multiple products, status, and pickup remark."""

    customer = models.ForeignKey(Customer, on_delete=models.CASCADE, related_name='orders')
    status = models.CharField(max_length=50, default='pending')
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


class HallInquiry(SoftDeleteModel):
    """Hall booking inquiry."""

    name = models.CharField(max_length=255)
    phone_number = models.CharField(max_length=20)
    booking_date = models.DateField()
    message = models.TextField(blank=True, default='')
    status = models.CharField(max_length=50, default='pending')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name_plural = 'Hall Inquiries'
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.name} - {self.booking_date}"


class ContactUs(SoftDeleteModel):
    """Website contact us submission with status and client IP address."""

    name = models.CharField(max_length=255)
    phone_number = models.CharField(max_length=20)
    message = models.TextField()
    status = models.CharField(max_length=50, default='pending')
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name_plural = 'Contact Us'
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.name} ({self.phone_number})"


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
