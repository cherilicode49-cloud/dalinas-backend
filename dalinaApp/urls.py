from django.urls import include, path
from rest_framework.routers import DefaultRouter
from rest_framework_simplejwt.views import TokenRefreshView

from dalinaApp.views import (
    AdminLoginView,
    AdminTrackingViewSet,
    CategoryViewSet,
    ContactUsViewSet,
    CustomerViewSet,
    HallInquiryViewSet,
    HomePageView,
    OrderViewSet,
    ProductViewSet,
    PublicContactUsCreateView,
    PublicHallInquiryCreateView,
    PublicOrderCreateView,
    TagViewSet,
    WebsiteMenuView,
)

admin_router = DefaultRouter()
admin_router.register(r'categories', CategoryViewSet, basename='admin-category')
admin_router.register(r'tags', TagViewSet, basename='admin-tag')
admin_router.register(r'products', ProductViewSet, basename='admin-product')
admin_router.register(r'customers', CustomerViewSet, basename='admin-customer')
admin_router.register(r'orders', OrderViewSet, basename='admin-order')
admin_router.register(r'hall-inquiries', HallInquiryViewSet, basename='admin-hall-inquiry')
admin_router.register(r'contact-us', ContactUsViewSet, basename='admin-contact-us')
admin_router.register(r'tracking', AdminTrackingViewSet, basename='admin-tracking')

urlpatterns = [
    # Public website / customer APIs
    path('home/', HomePageView.as_view(), name='website-home'),
    path('menu/', WebsiteMenuView.as_view(), name='website-menu'),
    path('customer/orders/', PublicOrderCreateView.as_view(), name='customer-order-create'),
    path('customer/hall-inquiries/', PublicHallInquiryCreateView.as_view(), name='customer-hall-inquiry-create'),
    path('customer/contact-us/', PublicContactUsCreateView.as_view(), name='customer-contact-us-create'),

    # Admin APIs
    path('admin/login/', AdminLoginView.as_view(), name='admin-login'),
    path('admin/token/refresh/', TokenRefreshView.as_view(), name='admin-token-refresh'),
    path('admin/', include(admin_router.urls)),
]
