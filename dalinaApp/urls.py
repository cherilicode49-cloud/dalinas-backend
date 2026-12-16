from django.urls import include, path
from rest_framework.routers import DefaultRouter

from dalinaApp.views import (
    AdminTrackingViewSet,
    CategoryViewSet,
    CustomerViewSet,
    HallInquiryViewSet,
    OrderViewSet,
    ProductViewSet,
    TagViewSet,
    WebsiteMenuView,
)

router = DefaultRouter()
router.register(r'categories', CategoryViewSet, basename='category')
router.register(r'tags', TagViewSet, basename='tag')
router.register(r'products', ProductViewSet, basename='product')
router.register(r'customers', CustomerViewSet, basename='customer')
router.register(r'orders', OrderViewSet, basename='order')
router.register(r'hall-inquiries', HallInquiryViewSet, basename='hall-inquiry')
router.register(r'admin-tracking', AdminTrackingViewSet, basename='admin-tracking')

urlpatterns = [
    path('menu/', WebsiteMenuView.as_view(), name='website-menu'),
    path('', include(router.urls)),
]
