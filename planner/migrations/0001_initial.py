from django.db import migrations, models

class Migration(migrations.Migration):
    initial = True
    dependencies = []
    operations = [migrations.CreateModel(name='Plan', fields=[
        ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
        ('thread_id', models.CharField(max_length=80, unique=True)),
        ('user_id', models.CharField(default='demo_user', max_length=120)),
        ('query', models.TextField()),
        ('state', models.JSONField(default=dict)),
        ('status', models.CharField(default='draft', max_length=30)),
        ('created_at', models.DateTimeField(auto_now_add=True)),
        ('updated_at', models.DateTimeField(auto_now=True)),
    ], options={'ordering': ['-updated_at']})]
