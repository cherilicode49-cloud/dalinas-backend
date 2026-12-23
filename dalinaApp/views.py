from decimal import Decimal, InvalidOperation

from django.db.models import Count, Prefetch, Q
from django.db.models.functions import Coalesce
from django.utils import timezone
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import generics, permissions, status, viewsets
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.tokens import RefreshToken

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
from dalinaApp.serializers import (
    AdminLoginResponseSerializer,
    AdminLoginSerializer,
    AdminTrackingSerializer,
    CategorySerializer,
    ContactUsSerializer,
    CustomerSerializer,
    HallInquirySerializer,
    HomeCategorySerializer,
    HomePageResponseSerializer,
    HomeProductSerializer,
    HomeTagSerializer,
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
        instance.soft_delete()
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
    parser_classes = [MultiPartParser, FormParser, JSONParser]
    filterset_fields = ['status']
    search_fields = ['title', 'description']
    ordering_fields = ['created_at', 'title']
    tracked_fields = ('title', 'description', 'image', 'status')


class TagViewSet(TrackedModelViewSet):
    queryset = Tag.objects.all()
    serializer_class = TagSerializer
    permission_classes = [permissions.IsAuthenticated]
    filterset_fields = ['status']
    search_fields = ['title']
    ordering_fields = ['created_at', 'title']
    tracked_fields = ('title', 'status')


class ProductViewSet(TrackedModelViewSet):
    queryset = Product.objects.select_related('category').prefetch_related('tags').all()
    serializer_class = ProductSerializer
    permission_classes = [permissions.IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser, JSONParser]
    filterset_fields = ['category', 'status', 'tags']
    search_fields = ['title', 'description', 'ingredients', 'allergen', 'category__title']
    ordering_fields = ['created_at', 'price', 'title']
    tracked_fields = ('category', 'title', 'description', 'ingredients', 'allergen', 'status', 'day_wise', 'price', 'discount_price', 'price_unit')

    @extend_schema(
        parameters=[
            OpenApiParameter(
                name='day_wise',
                type=str,
                location=OpenApiParameter.QUERY,
                required=False,
                description='Filter by day (all, mon..sun) or comma-separated days (e.g. mon,wed).',
            ),
            OpenApiParameter(
                name='days',
                type=str,
                location=OpenApiParameter.QUERY,
                required=False,
                description='Alias for day_wise filter (e.g. mon or mon,wed).',
            ),
        ],
    )
    def list(self, request, *args, **kwargs):
        return super().list(request, *args, **kwargs)

    def get_queryset(self):
        qs = super().get_queryset()
        day_param = self.request.query_params.get('day_wise') or self.request.query_params.get('days')
        if day_param:
            days = [d.strip().lower() for d in day_param.split(',') if d.strip()]
            if days:
                day_q = Q(day_wise__contains=['all'])
                for d in days:
                    day_q |= Q(day_wise__contains=[d])
                qs = qs.filter(day_q)
        return qs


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
    ordering_fields = ['created_at', 'status']

    @extend_schema(
        parameters=[
            OpenApiParameter(
                name='status',
                type=str,
                location=OpenApiParameter.QUERY,
                required=False,
                description='Filter orders by status string (or "all").',
            ),
        ],
    )
    def list(self, request, *args, **kwargs):
        return super().list(request, *args, **kwargs)

    def get_queryset(self):
        qs = super().get_queryset()
        status_param = self.request.query_params.get('status')
        if status_param:
            normalized = status_param.strip().lower()
            if normalized != 'all':
                qs = qs.filter(status=normalized)
        return qs


class PublicOrderCreateView(generics.CreateAPIView):
    """Public customer endpoint to place a multi-product order without admin authentication."""

    queryset = Order.objects.all()
    serializer_class = OrderSerializer
    permission_classes = [permissions.AllowAny]


class HallInquiryViewSet(viewsets.ModelViewSet):
    queryset = HallInquiry.objects.all()
    serializer_class = HallInquirySerializer
    permission_classes = [permissions.IsAuthenticated]
    filterset_fields = ['booking_date', 'status']
    search_fields = ['name', 'phone_number', 'message']
    ordering_fields = ['booking_date', 'created_at', 'status']


class PublicHallInquiryCreateView(generics.CreateAPIView):
    """Public website endpoint to submit a hall inquiry without authentication."""

    queryset = HallInquiry.objects.all()
    serializer_class = HallInquirySerializer
    permission_classes = [permissions.AllowAny]


def get_client_ip(request):
    """Extract client IP address from X-Forwarded-For or REMOTE_ADDR."""
    x_forwarded_for = request.META.get('HTTP_X_FORWARDED_FOR')
    if x_forwarded_for:
        return x_forwarded_for.split(',')[0].strip()
    return request.META.get('REMOTE_ADDR')


class ContactUsViewSet(viewsets.ModelViewSet):
    queryset = ContactUs.objects.all()
    serializer_class = ContactUsSerializer
    permission_classes = [permissions.IsAuthenticated]
    filterset_fields = ['status']
    search_fields = ['name', 'phone_number', 'message', 'ip_address']
    ordering_fields = ['created_at', 'status']

    def perform_create(self, serializer):
        serializer.save(ip_address=get_client_ip(self.request))


class PublicContactUsCreateView(generics.CreateAPIView):
    """Public website endpoint to submit a Contact Us message without authentication."""

    queryset = ContactUs.objects.all()
    serializer_class = ContactUsSerializer
    permission_classes = [permissions.AllowAny]

    def perform_create(self, serializer):
        serializer.save(ip_address=get_client_ip(self.request))


class AdminTrackingViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = AdminTracking.objects.select_related('admin_user').all()
    serializer_class = AdminTrackingSerializer
    permission_classes = [permissions.IsAdminUser]
    filterset_fields = ['action', 'model_name', 'admin_user']
    search_fields = ['description', 'model_name']
    ordering_fields = ['created_at']


class WebsiteMenuView(APIView):
    """Public website menu grouped by category with optional day-wise, price range, tags, and category filters."""

    permission_classes = [permissions.AllowAny]
    VALID_DAYS = ('all', 'today', 'mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun')

    @extend_schema(
        parameters=[
            OpenApiParameter(
                name='day',
                type=str,
                location=OpenApiParameter.QUERY,
                required=False,
                description='Optional day filter (all, today, mon..sun). Defaults to "all" (all categories & products).',
                enum=['all', 'today', 'mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun'],
            ),
            OpenApiParameter(
                name='days',
                type=str,
                location=OpenApiParameter.QUERY,
                required=False,
                description='Comma-separated days filter (e.g. mon,wed). Overrides day if provided.',
            ),
            OpenApiParameter(
                name='category',
                type=str,
                location=OpenApiParameter.QUERY,
                required=False,
                description='Filter by category ID or comma-separated IDs (e.g. 1,2).',
            ),
            OpenApiParameter(
                name='tags',
                type=str,
                location=OpenApiParameter.QUERY,
                required=False,
                description='Filter by tag ID or comma-separated tag IDs (e.g. 1,2).',
            ),
            OpenApiParameter(
                name='min_price',
                type=float,
                location=OpenApiParameter.QUERY,
                required=False,
                description='Minimum effective price filter.',
            ),
            OpenApiParameter(
                name='max_price',
                type=float,
                location=OpenApiParameter.QUERY,
                required=False,
                description='Maximum effective price filter.',
            ),
        ],
        responses={200: WebsiteMenuResponseSerializer},
    )
    def get(self, request):
        days_param = request.query_params.get('days')
        day_param = request.query_params.get('day')

        if days_param:
            selected_days = [d.strip().lower() for d in days_param.split(',') if d.strip()]
            invalid = [d for d in selected_days if d not in self.VALID_DAYS]
            if invalid or not selected_days:
                return Response(
                    {'detail': f'Invalid days "{days_param}". Allowed: {", ".join(self.VALID_DAYS)}.'},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            selected_days = [
                timezone.localdate().strftime('%a').lower() if d == 'today' else d
                for d in selected_days
            ]
            current_day = ','.join(selected_days)
        elif day_param:
            current_day = day_param.strip().lower()
            if current_day not in self.VALID_DAYS:
                return Response(
                    {'detail': f'Invalid day "{day_param}". Must be one of: {", ".join(self.VALID_DAYS)}.'},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            if current_day == 'today':
                current_day = timezone.localdate().strftime('%a').lower()
            selected_days = [current_day]
        else:
            current_day = 'all'
            selected_days = ['all']

        active_products = Product.objects.filter(status=True).annotate(
            effective_price=Coalesce('discount_price', 'price')
        )

        if 'all' not in selected_days:
            day_q = Q(day_wise__contains=['all'])
            for d in selected_days:
                day_q |= Q(day_wise__contains=[d])
            active_products = active_products.filter(day_q)

        tags_param = request.query_params.get('tags') or request.query_params.get('tag')
        if tags_param:
            try:
                tag_ids = [int(t.strip()) for t in tags_param.split(',') if t.strip()]
            except ValueError:
                return Response({'detail': 'Invalid tags parameter.'}, status=status.HTTP_400_BAD_REQUEST)
            if tag_ids:
                active_products = active_products.filter(tags__id__in=tag_ids).distinct()

        min_price_param = request.query_params.get('min_price')
        if min_price_param is not None and min_price_param != '':
            try:
                active_products = active_products.filter(effective_price__gte=Decimal(min_price_param))
            except InvalidOperation:
                return Response({'detail': 'Invalid min_price parameter.'}, status=status.HTTP_400_BAD_REQUEST)

        max_price_param = request.query_params.get('max_price')
        if max_price_param is not None and max_price_param != '':
            try:
                active_products = active_products.filter(effective_price__lte=Decimal(max_price_param))
            except InvalidOperation:
                return Response({'detail': 'Invalid max_price parameter.'}, status=status.HTTP_400_BAD_REQUEST)

        active_products = active_products.prefetch_related(
            Prefetch('tags', queryset=Tag.objects.filter(status=True)),
        )

        categories = Category.objects.filter(status=True)
        category_param = request.query_params.get('category')
        if category_param:
            try:
                cat_ids = [int(c.strip()) for c in category_param.split(',') if c.strip()]
            except ValueError:
                return Response({'detail': 'Invalid category parameter.'}, status=status.HTTP_400_BAD_REQUEST)
            if cat_ids:
                categories = categories.filter(id__in=cat_ids)

        categories = categories.prefetch_related(
            Prefetch('products', queryset=active_products)
        )
        non_empty_categories = [cat for cat in categories if cat.products.all()]

        serializer = WebsiteMenuCategorySerializer(
            non_empty_categories,
            many=True,
            context={'request': request},
        )
        return Response({'day': current_day, 'categories': serializer.data})


class HomePageView(APIView):
    """Public website home page API returning active categories, tags, and up to 10 best-seller/random menu products."""

    permission_classes = [permissions.AllowAny]

    @extend_schema(responses={200: HomePageResponseSerializer})
    def get(self, request):
        current_day = timezone.localdate().strftime('%a').lower()

        categories = Category.objects.filter(status=True)
        tags = Tag.objects.filter(status=True)

        best_sellers = (
            Product.objects.filter(
                status=True,
                category__status=True,
            )
            .select_related('category')
            .prefetch_related(Prefetch('tags', queryset=Tag.objects.filter(status=True)))
            .annotate(order_count=Count('order_items'))
            .order_by('-order_count', '?')[:10]
        )

        return Response(
            {
                'day': current_day,
                'categories': HomeCategorySerializer(categories, many=True, context={'request': request}).data,
                'tags': HomeTagSerializer(tags, many=True).data,
                'best_sellers': HomeProductSerializer(best_sellers, many=True, context={'request': request}).data,
            }
        )


class AdminLoginView(APIView):
    """Admin login endpoint supporting email or username + password."""

    permission_classes = [permissions.AllowAny]

    @extend_schema(
        request=AdminLoginSerializer,
        responses={200: AdminLoginResponseSerializer},
    )
    def post(self, request):
        serializer = AdminLoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.validated_data['user']

        if not user.is_staff:
            return Response(
                {'detail': 'Admin privileges are required.'},
                status=status.HTTP_403_FORBIDDEN,
            )

        refresh = RefreshToken.for_user(user)
        access_token = str(refresh.access_token)
        return Response(
            {
                'access': access_token,
                'refresh': str(refresh),
                'token': access_token,
                'user': {
                    'id': user.id,
                    'username': user.username,
                    'email': user.email,
                    'is_staff': user.is_staff,
                    'is_superuser': user.is_superuser,
                },
            },
            status=status.HTTP_200_OK,
        )
