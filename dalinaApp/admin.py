from django.contrib import admin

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
from dalinaApp.tracking import compute_changes, record_admin_action, snapshot_instance


class TrackedModelAdmin(admin.ModelAdmin):
    """Base ModelAdmin that logs create, update, price update, and delete actions."""

    tracked_fields = ()

    def save_model(self, request, obj, form, change):
        before = {}
        if change and obj.pk and self.tracked_fields:
            existing = obj.__class__.objects.filter(pk=obj.pk).first()
            if existing:
                before = snapshot_instance(existing, self.tracked_fields)

        super().save_model(request, obj, form, change)

        after = snapshot_instance(obj, self.tracked_fields) if self.tracked_fields else {}
        if not change:
            record_admin_action(
                user=request.user,
                action='CREATE',
                instance=obj,
                description=f"Created {obj.__class__.__name__}: {obj}",
                changes=after,
            )
        else:
            changes = compute_changes(before, after)
            is_price_change = (
                obj.__class__ is Product
                and ('price' in changes or 'discount_price' in changes)
            )
            action = 'PRICE_UPDATE' if is_price_change else 'UPDATE'
            record_admin_action(
                user=request.user,
                action=action,
                instance=obj,
                description=f"Updated {obj.__class__.__name__}: {obj}",
                changes=changes,
            )

    def delete_model(self, request, obj):
        obj_id = obj.pk
        desc = f"Deleted {obj.__class__.__name__}: {obj}"
        super().delete_model(request, obj)
        AdminTracking.objects.create(
            admin_user=request.user if request.user.is_authenticated else None,
            action='DELETE',
            model_name=obj.__class__.__name__,
            object_id=obj_id,
            description=desc,
            changes={},
        )


@admin.register(Category)
class CategoryAdmin(TrackedModelAdmin):
    list_display = ('id', 'title', 'status', 'created_at')
    list_filter = ('status',)
    search_fields = ('title', 'description')
    tracked_fields = ('title', 'description', 'image', 'status')


@admin.register(Tag)
class TagAdmin(TrackedModelAdmin):
    list_display = ('id', 'title', 'status', 'created_at')
    list_filter = ('status',)
    search_fields = ('title',)
    tracked_fields = ('title', 'status')


@admin.register(Product)
class ProductAdmin(TrackedModelAdmin):
    list_display = ('id', 'title', 'category', 'day_wise', 'price', 'discount_price', 'price_unit', 'status', 'created_at')
    list_filter = ('status', 'category', 'tags')
    search_fields = ('title', 'description')
    filter_horizontal = ('tags',)
    tracked_fields = ('category', 'title', 'description', 'ingredients', 'allergen', 'status', 'day_wise', 'image', 'price', 'discount_price', 'price_unit')


@admin.register(Customer)
class CustomerAdmin(admin.ModelAdmin):
    list_display = ('id', 'name', 'phone_number', 'created_at')
    search_fields = ('name', 'phone_number')


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 1


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ('id', 'customer', 'status', 'pickup_remark', 'created_at')
    list_filter = ('status', 'created_at')
    search_fields = ('customer__name', 'customer__phone_number', 'items__product__title')
    inlines = [OrderItemInline]


@admin.register(HallInquiry)
class HallInquiryAdmin(admin.ModelAdmin):
    list_display = ('id', 'name', 'phone_number', 'booking_date', 'status', 'created_at')
    list_filter = ('status', 'booking_date')
    search_fields = ('name', 'phone_number')


@admin.register(ContactUs)
class ContactUsAdmin(admin.ModelAdmin):
    list_display = ('id', 'name', 'phone_number', 'status', 'ip_address', 'created_at')
    list_filter = ('status', 'created_at')
    search_fields = ('name', 'phone_number', 'message', 'ip_address')


@admin.register(AdminTracking)
class AdminTrackingAdmin(admin.ModelAdmin):
    list_display = ('id', 'action', 'model_name', 'object_id', 'admin_user', 'description', 'created_at')
    list_filter = ('action', 'model_name', 'created_at')
    search_fields = ('description', 'model_name')
    readonly_fields = ('admin_user', 'action', 'model_name', 'object_id', 'description', 'changes', 'created_at')
