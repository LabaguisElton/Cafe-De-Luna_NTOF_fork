"""Accounts and access records. Existing table names preserve database upgrades."""

import uuid
from decimal import Decimal
from django.conf import settings
from django.core.validators import MinValueValidator, MaxValueValidator
from django.db import models
from core.constants import ZERO


class LoginAttempt(models.Model):
    """Only hashes are stored, never raw IP addresses or passwords."""

    key = models.CharField(max_length=64, unique=True)
    failures = models.PositiveSmallIntegerField(default=0)
    last_attempt = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "cafe_loginattempt"
