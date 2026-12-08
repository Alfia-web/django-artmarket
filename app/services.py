from decimal import Decimal
from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError
from rest_framework.exceptions import PermissionDenied
from auction.models import Auction, Rate
from openpyxl import Workbook
from openpyxl.styles import Font, Alignment
from io import BytesIO
from docx import Document

class ServiceAuction:
    @staticmethod
    def check_auc_time(auction):
        now = timezone.now()

        if now < auction.start_time:
            raise ValidationError("Торги ещё не начались")
        
        if now >= auction.end_time:
            raise ValidationError("Торги уже завершены")

    @staticmethod
    def get_current_price(auction):
        lastRate = Rate.objects.filter(auction=auction).order_by('-price').first()

        if lastRate:
            return lastRate.price

        return auction.start_price

    @staticmethod
    @transaction.atomic
    def add_rate(auction_id, user, price):
        auction = Auction.objects.select_for_update().filter(id=auction_id).first()

        if auction is None:
            raise ValidationError('Аукцион не найден')

        ServiceAuction.check_auc_time(auction)
        currentPrice = ServiceAuction.get_current_price(auction)

        price = Decimal(str(price))

        if price <= currentPrice:
            raise ValidationError("Ставка должна быть больше текущей цены")

        if auction.image.user_id == user.id:
            raise ValidationError('Нельзя делать ставки на собственную картину')

        return Rate.objects.create(
            auction=auction,
            user=user,
            price=price
        )

    @staticmethod
    def check_picture_edit_permission(image, user):
        if user.is_superuser: return

        if image.user_id != user.id:
            raise PermissionDenied("Нельзя изменять чужую картину")

        if Auction.objects.filter(image=image, start_time__lte=timezone.now()).exists():
            raise PermissionDenied('Нельзя изменять или удалять картину после начала торгов')

    @staticmethod
    def get_auction_winner(auction):
        rate = Rate.objects.filter(auction=auction).select_related('user').order_by('-price', '-id').first()
        
        if rate is None:
            return None

        return rate

    @staticmethod
    def sorted_raiting(user):
        return -user['total_spent']

    @staticmethod
    def get_raiting():
        raiting = {}
        now = timezone.now()

        for auction in Auction.objects.all():
            if auction.end_time > now or auction.end_time is None: continue

            rate = ServiceAuction.get_auction_winner(auction=auction)
            if rate is None: continue
            user_id = rate.user.id

            if user_id not in raiting:
                raiting[user_id] = {
                    'user_id': user_id,
                    'username': rate.user.username,
                    'total_spent': 0,
                    'auctions_won': 0
                }

            raiting[user_id]['total_spent'] += rate.price
            raiting[user_id]['auctions_won'] += 1

        return sorted(raiting.values(), key=ServiceAuction.sorted_raiting)

    @staticmethod
    @transaction.atomic
    def assign_winner(auction_id):
        auction = Auction.objects.select_for_update().filter(id=auction_id).first()

        if auction is None:
            raise ValidationError('Аукцион не найден')

        if timezone.now() < auction.end_time:
            return None

        if auction.winner:
            return auction.winner

        rate = ServiceAuction.get_auction_winner(auction)

        if rate is None:
            return None

        auction.winner = rate.user
        auction.save(update_fields=['winner'])

        return auction.winner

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
    