from django.db import models

class Plan(models.Model):
    thread_id = models.CharField(max_length=80, unique=True)
    user_id = models.CharField(max_length=120, default='demo_user')
    query = models.TextField()
    state = models.JSONField(default=dict)
    status = models.CharField(max_length=30, default='draft')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-updated_at']
