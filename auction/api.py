from io import BytesIO
from docx import Document
from django.db import transaction
from django.http import HttpResponse
from rest_framework.viewsets import GenericViewSet
from auction.models import *
from auction.serializers import *
from rest_framework.decorators import action
from rest_framework.response import Response
from django.contrib.auth import logout as django_logout
from django.contrib.auth import login as django_login
from django.contrib.auth import authenticate
from rest_framework.permissions import IsAuthenticated
from rest_framework import mixins, viewsets
from rest_framework import pagination
from app.services import ServiceAuction
from django.utils import timezone
from openpyxl import Workbook
from openpyxl.styles import Font, Alignment
from rest_framework.exceptions import ValidationError
import pyotp
from datetime import datetime
from rest_framework.permissions import IsAuthenticated
from auction.permissions import IsOwnerOrSuperuser, IsSuperuser, OTPRequired
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import AllowAny

class PictureViewSet(viewsets.ModelViewSet):
    queryset = (Picture.objects
        .select_related('user', 'genre', 'auction', 'auction__winner').prefetch_related('album_images').order_by('-id'))
    serializer_class = PictureSerializer
    pagination_class = pagination.PageNumberPagination

    def get_permissions(self):
        if self.action in ['create', 'update', 'destroy']:
            return [OTPRequired(), IsOwnerOrSuperuser()]

        if self.action == 'my_picture':
            return [OTPRequired()]

        return [AllowAny()]
    
    def create(self, request, *args, **kwargs):
        files = request.FILES.getlist('photos')
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        with transaction.atomic():
            extra = {}
            if 'image' not in request.FILES and files:
                extra['image'] = files[0]

            picture = serializer.save(user=request.user, **extra)

            if files:
                Image.objects.bulk_create(
                    [Image(picture=picture, imageToAlbum=f) for f in files]
                )

            start_price = request.data.get('start_price')
            start_time = request.data.get('start_time')
            end_time = request.data.get('end_time')

            if start_price and start_time and end_time:
                Auction.objects.create(
                    image=picture,
                    start_price=start_price,
                    start_time=start_time,
                    end_time=end_time,
                )

        picture = Picture.objects.get(pk=picture.pk)
        return Response(self.get_serializer(picture).data)

    def get_queryset(self):
        queryset = super().get_queryset()
        now = timezone.now()
        status = self.request.query_params.get('status')

        if status == 'soon':
            queryset = queryset.filter(auction__start_time__gt=now)
        elif status == 'active':
            queryset = queryset.filter(auction__start_time__lte=now, auction__end_time__gt=now)
        elif status == 'finished':
            queryset = queryset.filter(auction__end_time__lte=now)

        genre = self.request.query_params.get('genre')
        if genre:
            queryset = queryset.filter(genre_id=genre)

        return queryset

    def update(self, request, *args, **kwargs):
        image = self.get_object()
        ServiceAuction.check_picture_edit_permission(image, request.user)
        return super().update(request, *args, **kwargs)

    def destroy(self, request, *args, **kwargs):
        image = self.get_object()
        ServiceAuction.check_picture_edit_permission(image, request.user)
        return super().destroy(request, *args, **kwargs)

    @action(detail=False, url_path="my", methods=['GET'])
    def my_picture(self, request):
        user_pictures = self.get_queryset().filter(user=request.user)
        page = self.paginate_queryset(user_pictures)
        if page is not None:
            serializer = self.get_serializer(page, many=True)
            return self.get_paginated_response(serializer.data)
    
        serializer = self.get_serializer(user_pictures, many=True)
        return Response(serializer.data)

class AlbumImageViewSet(viewsets.ModelViewSet):
    queryset = Image.objects.all()
    serializer_class = AlbumImageSerializer

    def get_permissions(self):
        if self.action in ['create', 'update', 'destroy']:
            return [OTPRequired(), IsOwnerOrSuperuser()]

        return [AllowAny()]

    def perform_create(self, serializer):
        picture = serializer.validated_data['picture']

        if picture.user_id != self.request.user.id and not self.request.user.is_superuser:
            raise PermissionDenied("Нельзя добавлять фотографии в чужой альбом")

        serializer.save()

    def perform_update(self, serializer):
        picture = serializer.validated_data.get(
            'picture',
            self.get_object().picture
        )

        if picture.user_id != self.request.user.id and not self.request.user.is_superuser:
            raise PermissionDenied("Нельзя перемещать фотографии в чужой альбом")

        serializer.save()

class AuctionViewset(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    mixins.DestroyModelMixin,
    mixins.UpdateModelMixin,
    GenericViewSet
    ):

    def get_permissions(self):
        if self.action in ['create', 'update', 'destroy']:
            return [OTPRequired(), IsOwnerOrSuperuser()]

        return [AllowAny()]

    def perform_create(self, serializer):
        image = serializer.validated_data['image']

        if image.user_id != self.request.user.id and not self.request.user.is_superuser:
            raise PermissionDenied("Нельзя создавать аукцион для чужой картины")

        serializer.save()

    queryset = Auction.objects.select_related('winner', 'image')
    serializer_class = AuctionSerializer
    
    @action(detail=True, url_path="winner", methods=['GET'])
    def get_winner(self, request, pk=None):
        auction = self.get_object()

        if timezone.now() < auction.end_time:
            return Response(
                {'error': 'Аукцион ещё не завершён'},
            )

        rate = ServiceAuction.get_auction_winner(auction)

        if rate is None:
            auction.winner = None
            auction.save(update_fields=['winner'])

            return Response({
            'auction_id': auction.id,
            'winner': None,
            'message': 'На аукцион не поступило ставок'
        })

        auction.winner = rate.user
        auction.save(update_fields=['winner'])

        return Response({
            'auction_id': auction.id,
            'winner': {
                'id': rate.user.id,
                'username': rate.user.username
            },
            'winning_price': str(rate.price)
        })

    @action(detail=False, url_path="raiting", methods=['GET'])
    def get_raiting(self, request):
        raiting = ServiceAuction.get_raiting()     
        return Response(raiting)   

    @action(detail=False, url_path="raiting/export/excel", methods=['GET'])
    def export_exele(self, request):
        raiting = ServiceAuction.get_raiting() 

        workbook = Workbook()
        sheet = workbook.active
        sheet.title = 'Рейтинг покупателей'

        sheet.append([
            'Место',
            'Пользователь',
            'Количество выигрышей',
            'Общая сумма покупок'
        ])

        for index, user in enumerate(raiting, start=1):
            sheet.append([
                index, 
                user['username'],
                user['auctions_won'],
                float(user['total_spent'])
            ])

        for cell in sheet[1]:
            cell.font = Font(bold=True)
            cell.alignment = Alignment(horizontal='center')

        file = BytesIO()
        workbook.save(file)
        file.seek(0)

        response = HttpResponse(file.getvalue(), content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
        response['Content-Disposition'] = 'attachment; filename=raiting.xlsx'
        return response

    @action(detail=False, url_path="raiting/export/word", methods=['GET'])
    def export_word(self, request):
        raiting = ServiceAuction.get_raiting() 

        document = Document()
        document.add_heading('Рейтинг покупателей', level=1)
        table = document.add_table(rows=1, cols = 4)

        headers = ([
            'Место',
            'Пользователь',
            'Количество выигрышей',
            'Общая сумма покупок'
        ])

        for index, header in enumerate(headers):
            table.rows[0].cells[index].text = header

        for index, user in enumerate(raiting, start=1):
            cells = table.add_row().cells
            cells[0].text = str(index)
            cells[1].text = user['username']
            cells[2].text = str(user['auctions_won'])
            cells[3].text = str(user['total_spent'])

        file = BytesIO()
        document.save(file)
        file.seek(0)

        response = HttpResponse(file.getvalue(), content_type='application/vnd.openxmlformats-officedocument.wordprocessingml.document')
        response['Content-Disposition'] = 'attachment; filename=raiting.docx'
        return response

class RateViewset(
    mixins.ListModelMixin,
    mixins.CreateModelMixin, 
    mixins.DestroyModelMixin,
    GenericViewSet):

    def get_permissions(self):
        if self.action == 'create':
            return [OTPRequired()]

        if self.action == 'destroy':
            return [OTPRequired(), IsOwnerOrSuperuser()]

        return [AllowAny()]

    permission_classes = [IsAuthenticated]
    queryset = Rate.objects.select_related('user', 'auction', 'auction__winner', 'auction__image')
    serializer_class = RateSerializer

    @action(detail=False, url_path="auction/(?P<auction_id>[^/.]+)", methods=['GET'])
    def get_rates(self, request, auction_id=None):
        auction = Auction.objects.filter(id=auction_id).first()

        if auction is None:
            return Response({
                'MESSAGE': 'Аукцион не найден' 
            }, status=404)

        rates = self.get_queryset().filter(auction_id=auction_id).order_by('-price')
        rates_data = []

        for rate in rates:
            rates_data.append({
                'id': rate.id,
                'price': str(rate.price),
                'add_at': rate.add_at,
                'user': rate.user.username 
            })    

        return Response({
            'auction_id': auction_id,
            'current_price': str(ServiceAuction.get_current_price(auction)),
            'rates': rates_data
        })

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        auction = serializer.validated_data['auction']
        price = serializer.validated_data['price']

        rate = ServiceAuction.add_rate(
            auction.id, 
            request.user, 
            price)
        
        return Response(self.get_serializer(rate).data)

class GenreViewset(
    mixins.ListModelMixin,
    mixins.CreateModelMixin, 
    mixins.DestroyModelMixin,
    mixins.UpdateModelMixin,
    GenericViewSet):

    def get_permissions(self):
        if self.action in ['create', 'update', 'destroy']:
            return [OTPRequired(), IsSuperuser()]

        return [AllowAny()]

    queryset = Genre.objects.all()
    serializer_class = GenreSerializer

class ProfileViewset(GenericViewSet):
    permission_classes = [IsAuthenticated, OTPRequired]

    class OTPSerializer(serializers.Serializer):
        key = serializers.CharField()
        user_id = serializers.CharField()
        
    @action(detail=False, url_path='otp-login', methods=['POST'], serializer_class=OTPSerializer, permission_classes=[])
    def otp_login(self, *args, **kwargs):        
        serializer = self.get_serializer(data=self.request.data)
        serializer.is_valid(raise_exception=True)

        key = serializer.validated_data['key']
        user_id = self.request.session.get('otp_pending_user_id')
        pending_created = self.request.session.get('otp_pending_created')

        if datetime.now().timestamp() - pending_created > 300:
            self.request.session.pop('otp_pending_user_id', None)
            self.request.session.pop('otp_pending_created', None)
            raise ValidationError('Время подтверждения истекло')
        
        success = False

        if user_id is None:
            return Response({
                'success': success,
                'message': 'Время ожидания истекло. Войдите снова'
            }, status=400)

        user_id = self.request.session.get('otp_pending_user_id')
        user = User.objects.filter(id=user_id).first()
        profile = user.profile
        totp = pyotp.TOTP(profile.opt_key)

        if not totp.verify(key):
            return Response({
                'success': False,
                'message': 'Неверный код'
            }, status=400)

        django_login(self.request, user)
        self.request.session['otp_good'] = True

        print('OTP LOGIN SESSION:', dict(self.request.session))
        print('OTP LOGIN GOOD:', self.request.session.get('otp_good'))

        self.request.session.pop('otp_pending_user_id', None)
        self.request.session.pop('otp_pending_created', None)
        
        return Response({
            'success': True
        })

    @action(detail=False, url_path="me", methods=['GET'], permission_classes=[])
    def get_me(self, request, *args, **kwargs):
        user = request.user

        data = {
            'is_authenticated': user.is_authenticated,
            'is_superuser': user.is_authenticated and user.is_superuser
        }

        if user.is_authenticated:
            profile, created = Profile.objects.get_or_create(
                user=user,
                defaults={
                    'role': Profile.Role.undefined
                }
            )

            data.update({
                'username': user.username,
                'id': user.id,
                'role': profile.role
            })

        return Response(data)

    @action(detail=False, url_path="logout", methods=['POST'], permission_classes=[])
    def logout(self, *args, **kwargs):
        django_logout(self.request)
        return Response()

    @action(detail=False, url_path="login", methods=['POST'], permission_classes=[])
    def login(self, *args, **kwargs):
        username = self.request.data['username']
        password = self.request.data['password']

        user = authenticate(username=username, password=password)

        if user is None:
            return Response({
                'success': False
            }, status=400)

        profile = user.profile
        django_logout(self.request)
        self.request.session.pop('otp_good', None)
        self.request.session['otp_pending_user_id'] = user.id
        self.request.session['otp_pending_created'] = datetime.now().timestamp()

        if not profile.otp_enabled:
            return Response({
                'success': True,
                'otp_setup_required': True,
                'otp_uri': profile.get_otp_uri(),
                'user_id': user.id
            })

        return Response({
            'success': True,
            'otp_required': True,
            'user_id': user.id
        })
        
    @action(detail=False, url_path="confirm-otp", methods=['POST'], permission_classes=[])
    def confirm_otp(self, *args, **kwargs):
        serializer = self.OTPSerializer(data=self.request.data)

        if not serializer.is_valid():
            return Response(serializer.errors, status=400)

        key = serializer.validated_data['key']
        pending_user_id = self.request.session.get('otp_pending_user_id')
        pending_created = self.request.session.get('otp_pending_created')

        if not pending_user_id or not pending_created:
            raise ValidationError('Время подтверждения истекло')

        if datetime.now().timestamp() - pending_created > 300:
            self.request.session.pop('otp_pending_user_id', None)
            self.request.session.pop('otp_pending_created', None)
            raise ValidationError('Время подтверждения истекло')

        user = User.objects.filter(id=pending_user_id).first()

        if user is None:
            raise ValidationError('Пользователь не найден')

        success = False
        profile = user.profile

        if profile.otp_enabled:
            return Response({
                'success': success,
                'message': 'Аутентификатор уже подключён'
            }, status=400)

        totp = pyotp.TOTP(profile.opt_key)

        if not totp.verify(key):
            return Response({
                'success': success,
                'message': 'Неверный код'
            }, status=400)

        profile.otp_enabled = True
        profile.save(update_fields=['otp_enabled'])

        django_login(self.request, user)
        self.request.session['otp_good'] = True
        print('CONFIRM OTP SESSION:', dict(self.request.session))
        self.request.session.pop('otp_pending_user_id', None)
        self.request.session.pop('otp_pending_created', None)

        return Response({
            'success': True
        })
        