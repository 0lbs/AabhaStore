from rest_framework.views import exception_handler


def custom_exception_handler(exc, context):
    """Custom DRF exception handler returning consistent error format."""
    response = exception_handler(exc, context)

    if response is not None:
        # Normalize errors into a consistent structure
        data = response.data
        if isinstance(data, dict):
            detail = data.get('detail', 'Request failed')
            field_errors = {}
            for key, value in data.items():
                if key != 'detail':
                    field_errors[key] = value
            response.data = {
                'detail': str(detail),
                'code': getattr(exc, 'default_code', 'error'),
                'field_errors': field_errors,
            }

    return response