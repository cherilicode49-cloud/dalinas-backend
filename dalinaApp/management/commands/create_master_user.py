from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from rest_framework.authtoken.models import Token


class Command(BaseCommand):
    help = 'Create the master superuser and DRF auth token if it does not exist.'

    def add_arguments(self, parser):
        parser.add_argument('--username', default='masteradmin')
        parser.add_argument('--email', default='dalinas.admin@gmail.com')
        parser.add_argument('--password', default='admin@123')

    def handle(self, *args, **options):
        User = get_user_model()
        username = options['username']
        email = options['email']
        password = options['password']

        user, created = User.objects.get_or_create(
            username=username,
            defaults={
                'email': email,
                'is_staff': True,
                'is_superuser': True,
            },
        )
        user.email = email
        user.is_staff = True
        user.is_superuser = True
        user.set_password(password)
        user.save()

        if created:
            self.stdout.write(self.style.SUCCESS(f'Master user "{username}" created.'))
        else:
            self.stdout.write(self.style.SUCCESS(f'Master user "{username}" updated.'))

        token, _ = Token.objects.get_or_create(user=user)
        self.stdout.write(self.style.SUCCESS(f'Auth Token: {token.key}'))
