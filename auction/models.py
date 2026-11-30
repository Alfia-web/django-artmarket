from django.db import models
from django.contrib.auth.models import User
from django.db.models.signals import post_save
from django.dispatch import receiver
import pyotp

class Genre(models.Model):
    name = models.TextField("Жанр", default="Без жанра")
    def __str__(self):
        return self.name
    
class Picture(models.Model):
    name = models.TextField("Название")   
    image = models.ImageField("Картина",  upload_to='images/', null=True, blank=True)
    author = models.TextField("Автор", default="Неизвестный")
    user = models.ForeignKey(User, on_delete=models.CASCADE, null=True)
    genre = models.ForeignKey(Genre, on_delete=models.CASCADE, null=True)   
    class Meta:
        verbose_name = "Картина"
        verbose_name_plural = "Картины"

    def __str__(self):
        return self.name

class Image(models.Model):
    imageToAlbum = models.ImageField("Картина",  upload_to='images/')
    picture = models.ForeignKey(Picture, on_delete=models.CASCADE, null=True, related_name='album_images')
 
class Rate(models.Model):
    add_at = models.DateTimeField(auto_now_add=True)
    price = models.DecimalField(max_digits=10, decimal_places=2, default=1)
    user = models.ForeignKey(User, on_delete=models.CASCADE, null=False)
    auction = models.ForeignKey('Auction', on_delete=models.CASCADE, null=True)

class Auction(models.Model):
    start_price = models.DecimalField(max_digits=10, decimal_places=2, default=1)
    start_time = models.DateTimeField(null=True)
    end_time = models.DateTimeField(null=True)

    class Meta:
        verbose_name = "Аукцион"
        verbose_name_plural = "Аукционы"

    winner = models.ForeignKey(User, on_delete=models.CASCADE, null=True, blank=True)
    image = models.OneToOneField(Picture, on_delete=models.CASCADE, null=True, related_name='auction')
    
    def __str__(self):
        return str(self.id)

# у юзера точно есть профиль
# тут типа топ инфа - паспорт и тд
# джанго только даст имя, имайл, пароль
# в профиль ничё руками не добавляем
# в админе запретить добавление !
class Profile(models.Model):
    class Role(models.IntegerChoices):
        undefined = 0
        admin = 1

    user = models.OneToOneField("auth.User", on_delete=models.CASCADE, null=True, blank=True)
    role = models.IntegerField("Роль", choices=Role, default=Role.undefined)
    opt_key = models.CharField(max_length=32, blank=True, default='')
    otp_enabled = models.BooleanField(default=False) 

    def generate_otp_key(self):
        if not self.opt_key:
            self.opt_key = pyotp.random_base32()
            self.save(update_fields=['opt_key'])

        return self.opt_key 

    def get_otp_uri(self):
        totp = pyotp.TOTP(self.generate_otp_key())
        return totp.provisioning_uri(
            name = self.user.username,
            issuer_name='ArtMarket'
        )

    def __str__(self):
        return self.user.username if self.user else f"Profile {self.id}"

@receiver(post_save, sender=User)
def on_user_create(sender, instance, created, *args, **kwargs):
    if created:
        Profile.objects.create(user=instance, role=Profile.Role.undefined)