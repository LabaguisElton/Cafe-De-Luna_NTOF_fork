"""Café service: numbers."""
from decimal import Decimal
from decimal import InvalidOperation
from decimal import ROUND_HALF_UP
from django.core.exceptions import ValidationError




def money(value):
    try:
        result = Decimal(str(value))
        if not result.is_finite() or abs(result) > Decimal('99999999'):
            raise ValueError
        return result.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
    except (InvalidOperation, ValueError, TypeError):
        raise ValidationError('Enter a valid amount.')


def decimal_quantity(value):
    try:
        result = Decimal(str(value))
        if not result.is_finite() or abs(result) > Decimal('999999999'):
            raise ValueError
        if result != result.quantize(Decimal('0.001')):
            raise ValidationError('Use at most three decimal places for quantities.')
        return result
    except (InvalidOperation, ValueError, TypeError):
        raise ValidationError('Enter a valid quantity.')
