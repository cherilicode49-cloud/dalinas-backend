from django.db.models import Prefetch
from django.utils import timezone
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import permissions, status, viewsets
from rest_framework.response import Response
from rest_framework.views import APIView

from dalinaApp.models import (
    AdminTracking,
    Category,
    Customer,
    HallInquiry,
    Order,
    Product,
    Tag,
)
from dalinaApp.serializers import (
    AdminTrackingSerializer,
    CategorySerializer,
    CustomerSerializer,
    HallInquirySerializer,
    OrderSerializer,
    ProductSerializer,
    TagSerializer,
    WebsiteMenuCategorySerializer,
    WebsiteMenuResponseSerializer,
)
from dalinaApp.tracking import compute_changes, record_admin_action, snapshot_instance


class TrackedModelViewSet(viewsets.ModelViewSet):
    """ModelViewSet that records create, update, price update, and delete events to AdminTracking."""

    tracked_fields = ()

    def perform_create(self, serializer):
        instance = serializer.save()
        after = snapshot_instance(instance, self.tracked_fields) if self.tracked_fields else {}
        record_admin_action(
            user=self.request.user,
            action='CREATE',
            instance=instance,
            description=f"Created {instance.__class__.__name__}: {instance}",
            changes=after,
        )

    def perform_update(self, serializer):
        before = snapshot_instance(serializer.instance, self.tracked_fields) if self.tracked_fields else {}
        instance = serializer.save()
        after = snapshot_instance(instance, self.tracked_fields) if self.tracked_fields else {}
        changes = compute_changes(before, after)
        is_price_change = (
            instance.__class__ is Product
            and ('price' in changes or 'discount_price' in changes)
        )
        action = 'PRICE_UPDATE' if is_price_change else 'UPDATE'
        record_admin_action(
            user=self.request.user,
            action=action,
            instance=instance,
            description=f"Updated {instance.__class__.__name__}: {instance}",
            changes=changes,
        )

    def perform_destroy(self, instance):
        obj_id = instance.pk
        model_name = instance.__class__.__name__
        desc = f"Deleted {model_name}: {instance}"
        instance.delete()
        AdminTracking.objects.create(
            admin_user=self.request.user if self.request.user.is_authenticated else None,
            action='DELETE',
            model_name=model_name,
            object_id=obj_id,
            description=desc,
            changes={},
        )


class CategoryViewSet(TrackedModelViewSet):
    queryset = Category.objects.all()
    serializer_class = CategorySerializer
    permission_classes = [permissions.IsAuthenticated]
    filterset_fields = ['status']
    search_fields = ['title', 'description']
    ordering_fields = ['created_at', 'title']
    tracked_fields = ('title', 'description', 'status')


class TagViewSet(TrackedModelViewSet):
    queryset = Tag.objects.all()
    serializer_class = TagSerializer
    permission_classes = [permissions.IsAuthenticated]
    filterset_fields = ['status']
    search_fields = ['title']
    ordering_fields = ['created_at', 'title']
    tracked_fields = ('title', 'status')


class ProductViewSet(TrackedModelViewSet):
    queryset = Product.objects.select_related('category').prefetch_related('tags', 'images').all()
    serializer_class = ProductSerializer
    permission_classes = [permissions.IsAuthenticated]
    filterset_fields = ['category', 'status', 'day_wise', 'tags']
    search_fields = ['title', 'description', 'category__title']
    ordering_fields = ['created_at', 'price', 'title']
    tracked_fields = ('category', 'title', 'description', 'status', 'day_wise', 'price', 'discount_price')


class CustomerViewSet(viewsets.ModelViewSet):
    queryset = Customer.objects.all()
    serializer_class = CustomerSerializer
    permission_classes = [permissions.IsAuthenticated]
    search_fields = ['name', 'phone_number']
    ordering_fields = ['created_at', 'name']


class OrderViewSet(viewsets.ModelViewSet):
    queryset = Order.objects.select_related('customer').prefetch_related('items__product').all()
    serializer_class = OrderSerializer
    permission_classes = [permissions.IsAuthenticated]
    filterset_fields = ['customer']
    search_fields = ['customer__name', 'customer__phone_number', 'items__product__title', 'pickup_remark']
    ordering_fields = ['created_at']


class HallInquiryViewSet(viewsets.ModelViewSet):
    queryset = HallInquiry.objects.all()
    serializer_class = HallInquirySerializer
    permission_classes = [permissions.IsAuthenticated]
    filterset_fields = ['booking_date']
    search_fields = ['name', 'phone_number']
    ordering_fields = ['booking_date', 'created_at']


class AdminTrackingViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = AdminTracking.objects.select_related('admin_user').all()
    serializer_class = AdminTrackingSerializer
    permission_classes = [permissions.IsAdminUser]
    filterset_fields = ['action', 'model_name', 'admin_user']
    search_fields = ['description', 'model_name']
    ordering_fields = ['created_at']


class WebsiteMenuView(APIView):
    """Public website menu grouped by category and filtered by current system day (including 'all') or ?day=."""

    permission_classes = [permissions.AllowAny]
    VALID_DAYS = ('all', 'mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun')

    @extend_schema(
        parameters=[
            OpenApiParameter(
                name='day',
                type=str,
                location=OpenApiParameter.QUERY,
                required=False,
                description='Optional day filter (all, mon..sun). Defaults to current system day (includes both that day and "all").',
                enum=['all', 'mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun'],
            ),
        ],
        responses={200: WebsiteMenuResponseSerializer},
    )
    def get(self, request):
        day_param = request.query_params.get('day')
        if day_param:
            current_day = day_param.strip().lower()
            if current_day not in self.VALID_DAYS:
                return Response(
                    {'detail': f'Invalid day "{day_param}". Must be one of: {", ".join(self.VALID_DAYS)}.'},
                    status=status.HTTP_400_BAD_REQUEST,
                )
        else:
            current_day = timezone.localdate().strftime('%a').lower()

        product_filter = {'status': True}
        if current_day != 'all':
            product_filter['day_wise__in'] = ['all', current_day]

        active_products = Product.objects.filter(**product_filter).prefetch_related(
            Prefetch('tags', queryset=Tag.objects.filter(status=True)),
            'images',
        )

        categories = Category.objects.filter(status=True).prefetch_related(
            Prefetch('products', queryset=active_products)
        )
        non_empty_categories = [cat for cat in categories if cat.products.all()]

        serializer = WebsiteMenuCategorySerializer(
            non_empty_categories,
            many=True,
            context={'request': request},
        )
        return Response({'day': current_day, 'categories': serializer.data})
