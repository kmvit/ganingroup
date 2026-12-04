from functools import wraps

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.contrib.auth.views import redirect_to_login
from django.shortcuts import render
from django.urls import reverse
from django.views.decorators.cache import never_cache


MODERATOR_GROUP = 'Кабинет: модераторы'
MANAGER_GROUP = 'Кабинет: менеджеры'


def cabinet_role(user):
    if not user.is_authenticated or not user.is_active:
        return None
    if user.is_superuser:
        return 'moderator'
    roles = set(user.groups.filter(name__in=[MODERATOR_GROUP, MANAGER_GROUP]).values_list('name', flat=True))
    if MODERATOR_GROUP in roles:
        return 'moderator'
    if MANAGER_GROUP in roles:
        return 'manager'
    return None


def manager_accounts():
    return get_user_model().objects.filter(
        groups__name=MANAGER_GROUP, is_staff=False, is_superuser=False, user_permissions__isnull=True,
    ).exclude(groups__in=Group.objects.exclude(name=MANAGER_GROUP))


def cabinet_access(view=None, *, moderator=False):
    def decorate(handler):
        @never_cache
        @wraps(handler)
        def protected(request, *args, **kwargs):
            if not request.user.is_authenticated:
                return redirect_to_login(request.get_full_path(), reverse('cabinet:login'))
            role = cabinet_role(request.user)
            if role is None or (moderator and role != 'moderator'):
                return render(request, 'cabinet/forbidden.html', status=403)
            request.cabinet_role = role
            return handler(request, *args, **kwargs)

        return protected

    return decorate(view) if view else decorate
