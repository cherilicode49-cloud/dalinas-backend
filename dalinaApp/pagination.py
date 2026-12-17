from rest_framework.pagination import PageNumberPagination


class StandardResultsSetPagination(PageNumberPagination):
    """Default pagination returning 10 items per page, with optional ?page_size= override."""

    page_size = 10
    page_size_query_param = 'page_size'
    max_page_size = 100
