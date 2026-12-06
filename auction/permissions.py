from rest_framework.permissions import BasePermission
from auction.models import Picture, Auction, Rate, Image
from django.utils import timezone

class IsSuperuser(BasePermission):
    def has_permission(self, request, view):
        return bool(
            request.user
            and request.user.is_authenticated
            and request.user.is_superuser
        )

class IsOwnerOrSuperuser(BasePermission):
    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated)

    def has_object_permission(self, request, view, obj):
        if request.user.is_superuser:
            return True

        if isinstance(obj, Picture):
            return obj.user_id == request.user.id

        if isinstance(obj, Auction):
            return(
                obj.image.user_id == request.user.id and
                timezone.now() < obj.start_time
            )

        if isinstance(obj, Rate):
            return obj.user_id == request.user.id

        if isinstance(obj, Image):
            return obj.picture.user_id == request.user.id

        return 
    
class OTPRequired(BasePermission):
    def has_permission(self, request, view):
        print('ACTION:', view.action)
        print('USER:', request.user)
        print('AUTHENTICATED:', request.user.is_authenticated)
        print('OTP_GOOD:', request.session.get('otp_good'))

        return bool(
            request.user
            and request.user.is_authenticated
            and request.session.get('otp_good', False)
        )